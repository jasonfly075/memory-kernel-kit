"""Implementation of `mk backup` with flock, git fsck, verified git bundle, and honest 3-stage status."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple


_BUNDLE_TS_RE = re.compile(r"(\d{8}-\d{6}Z)(?:-\d+)?\.bundle$")


def _run_git(kernel_dir: Path, args: List[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(kernel_dir), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".partial")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _parse_bundle_timestamp(path: Path) -> datetime:
    match = _BUNDLE_TS_RE.search(path.name)
    if match:
        return datetime.strptime(match.group(1), "%Y%m%d-%H%M%SZ").replace(tzinfo=timezone.utc)
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)


def _prune_bundles(
    dest_dir: Path,
    repo_prefix: str,
    now_utc: datetime,
    keep_days: int,
    keep_newest: int,
) -> Tuple[List[str], List[str]]:
    """Apply retention policy: keep newest N, keep within D days, and keep 1 monthly snapshot per YYYYMM."""
    bundles = sorted(
        dest_dir.glob(f"{repo_prefix}-*.bundle"),
        key=lambda p: (_parse_bundle_timestamp(p), p.name),
        reverse=True,
    )
    cutoff = now_utc - timedelta(days=max(0, keep_days))

    keep_set = set()
    # 1. Keep newest N bundles
    for b in bundles[: max(1, keep_newest)]:
        keep_set.add(b.name)

    # 2. Keep all bundles within keep_days
    for b in bundles:
        if _parse_bundle_timestamp(b) >= cutoff:
            keep_set.add(b.name)

    # 3. Keep 1 monthly snapshot (latest in each YYYYMM calendar month)
    monthly_seen: Dict[str, str] = {}
    for b in bundles:
        ym = _parse_bundle_timestamp(b).strftime("%Y%m")
        if ym not in monthly_seen:
            monthly_seen[ym] = b.name
            keep_set.add(b.name)

    retained: List[str] = []
    pruned: List[str] = []
    for b in bundles:
        if b.name in keep_set:
            retained.append(b.name)
        else:
            b.unlink(missing_ok=True)
            sha_sidecar = b.with_name(b.name + ".sha256")
            sha_sidecar.unlink(missing_ok=True)
            pruned.append(b.name)

    return retained, pruned


def run_backup(
    *,
    kernel_dir: Path,
    dest_dir: Path,
    state_dir: Optional[Path] = None,
    keep_days: int = 14,
    keep_newest: int = 3,
) -> int:
    """Create a cryptographically verified git bundle backup with honest 3-stage status reporting."""
    if not kernel_dir.is_dir():
        print(f"ERROR: Kernel directory not found: {kernel_dir}", file=sys.stderr)
        return 1

    kernel_abs = kernel_dir.resolve()
    dest_abs = dest_dir.resolve()
    state_abs = (state_dir if state_dir is not None else dest_abs / ".mk-backup-state").resolve()
    staging_dir = state_abs / "staging"
    dest_abs.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)

    lock_path = state_abs / "backup.lock"
    status_path = state_abs / "status.json"
    now_utc = datetime.now(timezone.utc)
    iso_now = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    with lock_path.open("a+", encoding="utf-8") as lock_fh:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(
                f"ERROR: Another backup process currently holds lock: {lock_path}",
                file=sys.stderr,
            )
            return 4

        try:
            # 1. Verify Git repository & HEAD
            inside = _run_git(kernel_abs, ["rev-parse", "--is-inside-work-tree"])
            if inside.returncode != 0 or inside.stdout.strip() != "true":
                print(f"ERROR: `{kernel_abs}` is not a valid Git repository.", file=sys.stderr)
                return 1

            head_check = _run_git(kernel_abs, ["rev-parse", "--verify", "HEAD"])
            if head_check.returncode != 0:
                print(
                    f"ERROR: Git repository `{kernel_abs}` has no commits yet; cannot create bundle.",
                    file=sys.stderr,
                )
                return 1

            # 2. Full Git object integrity check
            fsck = _run_git(kernel_abs, ["fsck", "--full"])
            if fsck.returncode != 0:
                payload = {
                    "schema_version": 1,
                    "timestamp_utc": iso_now,
                    "kernel": str(kernel_abs),
                    "dest": str(dest_abs),
                    "git_fsck": "failed",
                    "stages": {
                        "bundle": "failed",
                        "copy": "not_run",
                        "cloud_sync": "unknown",
                    },
                    "error": (fsck.stderr or fsck.stdout).strip(),
                }
                _atomic_write_text(status_path, json.dumps(payload, indent=2) + "\n")
                print(f"ERROR: `git fsck --full` failed:\n{fsck.stderr}", file=sys.stderr)
                return 2

            # 3. Atomic .partial git bundle creation + verification
            repo_slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", kernel_abs.name).strip("-") or "kernel"
            ts_tag = now_utc.strftime("%Y%m%d-%H%M%SZ")
            bundle_name = f"{repo_slug}-{ts_tag}.bundle"
            suffix = 2
            while (dest_abs / bundle_name).exists():
                bundle_name = f"{repo_slug}-{ts_tag}-{suffix}.bundle"
                suffix += 1

            staging_partial = staging_dir / f"{bundle_name}.partial"
            staging_bundle = staging_dir / bundle_name
            staging_partial.unlink(missing_ok=True)

            create_res = _run_git(kernel_abs, ["bundle", "create", str(staging_partial), "--all"])
            if create_res.returncode != 0:
                staging_partial.unlink(missing_ok=True)
                print(f"ERROR: `git bundle create` failed:\n{create_res.stderr}", file=sys.stderr)
                return 2

            verify_res = _run_git(kernel_abs, ["bundle", "verify", str(staging_partial)])
            if verify_res.returncode != 0:
                staging_partial.unlink(missing_ok=True)
                print(f"ERROR: `git bundle verify` failed:\n{verify_res.stderr}", file=sys.stderr)
                return 2

            os.replace(staging_partial, staging_bundle)
            staging_sha = _sha256_file(staging_bundle)

            # 4. Copy to destination with fsync + SHA-256 verification + atomic rename
            dest_partial = dest_abs / f"{bundle_name}.partial"
            dest_bundle = dest_abs / bundle_name
            dest_partial.unlink(missing_ok=True)
            shutil.copyfile(staging_bundle, dest_partial)
            with dest_partial.open("rb+") as fh:
                fh.flush()
                os.fsync(fh.fileno())

            dest_sha = _sha256_file(dest_partial)
            if dest_sha != staging_sha:
                dest_partial.unlink(missing_ok=True)
                staging_bundle.unlink(missing_ok=True)
                print(
                    "ERROR: SHA-256 mismatch after copying bundle to destination.",
                    file=sys.stderr,
                )
                return 2

            os.replace(dest_partial, dest_bundle)
            sidecar_path = dest_abs / f"{bundle_name}.sha256"
            _atomic_write_text(sidecar_path, f"{dest_sha}  {bundle_name}\n")
            size_bytes = dest_bundle.stat().st_size
            staging_bundle.unlink(missing_ok=True)

            # 5. Apply retention & monthly snapshot pruning
            retained, pruned = _prune_bundles(
                dest_dir=dest_abs,
                repo_prefix=repo_slug,
                now_utc=now_utc,
                keep_days=keep_days,
                keep_newest=keep_newest,
            )

            # 6. Write honest three-stage status.json
            status_payload = {
                "schema_version": 1,
                "timestamp_utc": iso_now,
                "kernel": str(kernel_abs),
                "dest": str(dest_abs),
                "bundle_file": bundle_name,
                "bundle_path": str(dest_bundle),
                "sha256_file": str(sidecar_path),
                "sha256": dest_sha,
                "size_bytes": size_bytes,
                "git_fsck": "ok",
                "stages": {
                    "bundle": "verified",
                    "copy": "verified",
                    "cloud_sync": "unknown",
                },
                "cloud_sync_note": (
                    "Local bundle creation and destination copy SHA-256 are verified. "
                    "Remote cloud sync is not observable from the local filesystem and is "
                    "intentionally reported as `unknown`."
                ),
                "retention_policy": {
                    "keep_days": keep_days,
                    "keep_newest": keep_newest,
                    "monthly_snapshot": True,
                },
                "retained_bundles": retained,
                "pruned_bundles": pruned,
            }
            _atomic_write_text(status_path, json.dumps(status_payload, indent=2) + "\n")

            print(f"Backup complete: {dest_bundle}")
            print(f"  SHA-256:    {dest_sha}")
            print(f"  Sidecar:    {sidecar_path}")
            print(f"  Size:       {size_bytes} bytes")
            print("  Stages:     bundle=verified, copy=verified, cloud_sync=unknown")
            print(f"  Retained:   {len(retained)} bundle(s), Pruned: {len(pruned)}")
            print(f"  Status:     {status_path}")
            return 0
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
