"""Implementation of `mk doctor`."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import List, Tuple

from .constants import CORE_KERNEL_FILES, DEFAULT_MAX_ENTRY_BYTES
from .guards import check_locked_conflict, iter_markdown_files, scan_secrets
from .models import parse_candidate_file


_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_TABLE_BACKTICK_PATH_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|")
_SCANNABLE_SUFFIXES = frozenset({".md", ".txt", ".yaml", ".yml", ".json", ".toml"})


def _check_markdown_links(kernel_dir: Path) -> List[str]:
    broken: List[str] = []
    kernel_abs = kernel_dir.resolve()

    for md_path in iter_markdown_files(kernel_dir):
        rel_md = md_path.relative_to(kernel_dir).as_posix()
        in_fence = False
        for line_no, line in enumerate(md_path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            # 1. Standard Markdown links [text](relative/path.md#anchor)
            for raw_target in _MD_LINK_RE.findall(line):
                target = raw_target.strip().split()[0].strip("<>")
                if (
                    not target
                    or target.startswith("#")
                    or target.startswith(("http://", "https://", "mailto:", "file://"))
                ):
                    continue
                path_part = target.split("#", 1)[0].split("?", 1)[0].strip()
                if not path_part:
                    continue
                candidate = (md_path.parent / path_part).resolve()
                if not candidate.exists():
                    broken.append(f"{rel_md}:{line_no} -> `{target}` (missing)")

            # 2. Routing table file references inside AGENTS.md (| `file.md` | ... |)
            if rel_md == "AGENTS.md":
                tbl_match = _TABLE_BACKTICK_PATH_RE.match(line.strip())
                if tbl_match:
                    ref = tbl_match.group(1).strip()
                    if any(ch in ref for ch in ("*", "<", ">", " ")):
                        continue
                    if ref.endswith("/") or "." in ref or "/" in ref:
                        candidate = (kernel_abs / ref).resolve()
                        if not candidate.exists():
                            broken.append(f"{rel_md}:{line_no} -> `{ref}` (routing target missing)")

    return broken


def _scan_repo_secrets(kernel_dir: Path) -> List[str]:
    hits: List[str] = []
    for path in sorted(kernel_dir.rglob("*")):
        if ".git" in path.parts or not path.is_file():
            continue
        if path.suffix.lower() not in _SCANNABLE_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(kernel_dir).as_posix()
        for finding in scan_secrets(text):
            hits.append(f"{rel}:{finding.line_no} [{finding.rule}] {finding.redacted}")
    return hits


def run_doctor(kernel_dir: Path, max_entry_bytes: int = DEFAULT_MAX_ENTRY_BYTES) -> int:
    """Run whole-kernel health diagnostics and output a structured report."""
    if not kernel_dir.is_dir():
        print(f"ERROR: Kernel directory not found: {kernel_dir}", file=sys.stderr)
        return 1

    rows: List[Tuple[str, str, str]] = []
    details: List[str] = []
    failures = 0

    # 1. Core files presence
    missing_core = [rel for rel in CORE_KERNEL_FILES if not (kernel_dir / rel).is_file()]
    if not (kernel_dir / "inbox" / "pending").is_dir():
        missing_core.append("inbox/pending/")
    if missing_core:
        failures += 1
        rows.append(("Core Structure", "FAIL", f"Missing {len(missing_core)} item(s)"))
        for item in missing_core:
            details.append(f"[FAIL] Core Structure: missing `{item}`")
    else:
        rows.append(("Core Structure", "PASS", f"All {len(CORE_KERNEL_FILES)} core files + pending inbox present"))

    # 2. AGENTS.md byte budget
    agents_path = kernel_dir / "AGENTS.md"
    if agents_path.is_file():
        size = len(agents_path.read_bytes())
        if size > max_entry_bytes:
            failures += 1
            rows.append(("Router Byte Budget", "FAIL", f"{size} / {max_entry_bytes} bytes (exceeded)"))
            details.append(
                f"[FAIL] Router Byte Budget: AGENTS.md is {size} bytes (> {max_entry_bytes} bytes)"
            )
        else:
            rows.append(("Router Byte Budget", "PASS", f"{size} / {max_entry_bytes} bytes"))
    else:
        failures += 1
        rows.append(("Router Byte Budget", "FAIL", "AGENTS.md missing"))

    # 3. Markdown relative link integrity
    broken_links = _check_markdown_links(kernel_dir)
    if broken_links:
        failures += 1
        rows.append(("Relative Links", "FAIL", f"{len(broken_links)} broken link(s)"))
        for item in broken_links:
            details.append(f"[FAIL] Broken Link: {item}")
    else:
        rows.append(("Relative Links", "PASS", "0 broken relative links"))

    # 4. Secret scan across repository
    secret_hits = _scan_repo_secrets(kernel_dir)
    if secret_hits:
        failures += 1
        rows.append(("Secret Guard Scan", "FAIL", f"{len(secret_hits)} potential secret(s) detected"))
        for hit in secret_hits:
            details.append(f"[FAIL] Secret Detected: {hit}")
    else:
        rows.append(("Secret Guard Scan", "PASS", "0 secrets detected"))

    # 5. Stalled conflict_hold & pending queue telemetry
    pending_dir = kernel_dir / "inbox" / "pending"
    pending_files = sorted(pending_dir.glob("*.md")) if pending_dir.is_dir() else []
    conflict_ids: List[str] = []
    for p in pending_files:
        cand = parse_candidate_file(p)
        conflict = check_locked_conflict(
            kernel_dir=kernel_dir,
            target=cand.target,
            action=cand.action,
            title=cand.title,
            summary=cand.summary,
            body=cand.proposed_content,
        )
        if cand.action == "conflict_hold" or conflict.is_conflict:
            conflict_ids.append(cand.candidate_id)

    if conflict_ids:
        rows.append(
            (
                "Pending & Conflicts",
                "WARN",
                f"{len(pending_files)} pending ({len(conflict_ids)} conflict_hold awaiting human sign-off)",
            )
        )
        for cid in conflict_ids:
            details.append(f"[WARN] Stalled conflict_hold: `{cid}`")
    else:
        rows.append(("Pending & Conflicts", "PASS", f"{len(pending_files)} pending (0 conflict_hold)"))

    headers = ("Check", "Status", "Details")
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    print(f"Memory Kernel Doctor Report — {kernel_dir.resolve()}\n")
    print(" | ".join(headers[i].ljust(widths[i]) for i in range(3)))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(" | ".join(row[i].ljust(widths[i]) for i in range(3)))

    if details:
        print("\nFindings:")
        for line in details:
            print(f"  - {line}")

    overall = "HEALTHY" if failures == 0 else f"UNHEALTHY ({failures} failed check(s))"
    print(f"\nOverall: {overall}")
    return 0 if failures == 0 else 1
