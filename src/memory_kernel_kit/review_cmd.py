"""Implementation of `mk review`."""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from .guards import check_locked_conflict, scan_secrets
from .models import Candidate, parse_candidate_file


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def _resolve_candidate(pending_dir: Path, identifier: str) -> Tuple[Optional[Path], str]:
    if not pending_dir.is_dir():
        return None, f"Pending directory does not exist: {pending_dir}"

    direct = pending_dir / identifier
    if direct.is_file():
        return direct, ""
    if not identifier.endswith(".md"):
        with_ext = pending_dir / f"{identifier}.md"
        if with_ext.is_file():
            return with_ext, ""

    candidates = sorted(pending_dir.glob("*.md"))
    prefix_matches = [
        p for p in candidates if p.stem == identifier or p.stem.startswith(identifier) or p.name.startswith(identifier)
    ]
    if len(prefix_matches) == 1:
        return prefix_matches[0], ""
    if len(prefix_matches) > 1:
        names = ", ".join(p.name for p in prefix_matches)
        return None, f"Ambiguous candidate identifier `{identifier}`; matches: {names}"
    return None, f"Pending candidate not found: `{identifier}`"


def _normalize_heading(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text.lower()).strip()


def _insert_into_target(target_path: Path, section: str, promoted_block: str, candidate_id: str, timestamp: str) -> None:
    """Insert promoted Markdown content into target file (under matching section if found)."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    provenance = f"<!-- promoted: {candidate_id} ({timestamp}) -->"
    snippet = f"{provenance}\n{promoted_block.strip()}"

    if not target_path.exists():
        header = f"Status: active\nUpdated: {timestamp[:10]}\n\n# {target_path.stem}\n\n"
        target_path.write_text(header + snippet + "\n", encoding="utf-8")
        return

    existing = target_path.read_text(encoding="utf-8")
    if not section:
        updated = existing.rstrip("\n") + "\n\n" + snippet + "\n"
        target_path.write_text(updated, encoding="utf-8")
        return

    lines = existing.splitlines()
    wanted = _normalize_heading(section)
    insert_idx: Optional[int] = None
    in_fence = False
    found_level = 0

    for idx, line in enumerate(lines):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        heading_text = m.group(2).strip()
        if found_level == 0:
            if _normalize_heading(heading_text) == wanted or heading_text.lower() == section.lower():
                found_level = level
        else:
            if level <= found_level:
                insert_idx = idx
                break

    if found_level == 0:
        updated = existing.rstrip("\n") + f"\n\n## {section}\n\n{snippet}\n"
        target_path.write_text(updated, encoding="utf-8")
        return

    if insert_idx is None:
        updated = existing.rstrip("\n") + "\n\n" + snippet + "\n"
        target_path.write_text(updated, encoding="utf-8")
        return

    before = "\n".join(lines[:insert_idx]).rstrip("\n")
    after = "\n".join(lines[insert_idx:]).lstrip("\n")
    updated = f"{before}\n\n{snippet}\n\n{after}\n"
    target_path.write_text(updated, encoding="utf-8")


def _archive_candidate(cand_path: Path, processed_dir: Path, footer: str) -> Path:
    processed_dir.mkdir(parents=True, exist_ok=True)
    dest = processed_dir / cand_path.name
    suffix = 2
    while dest.exists():
        dest = processed_dir / f"{cand_path.stem}-{suffix}{cand_path.suffix}"
        suffix += 1
    content = cand_path.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + footer.strip() + "\n"
    dest.write_text(content, encoding="utf-8")
    cand_path.unlink()
    return dest


def _audit_candidates(kernel_dir: Path) -> int:
    pending_dir = kernel_dir / "inbox" / "pending"
    if not pending_dir.is_dir():
        print(f"No pending directory found at: {pending_dir}")
        return 0

    files = sorted(pending_dir.glob("*.md"))
    if not files:
        print("Audit complete: 0 pending candidates.")
        return 0

    safe_count = 0
    conflict_count = 0
    secret_count = 0

    rows: List[Tuple[str, str, str, str, str]] = []
    notes: List[str] = []

    for md_path in files:
        cand: Candidate = parse_candidate_file(md_path)
        secrets = scan_secrets(cand.raw_text)
        conflict = check_locked_conflict(
            kernel_dir=kernel_dir,
            target=cand.target,
            action=cand.action,
            title=cand.title,
            summary=cand.summary,
            body=cand.proposed_content,
        )

        if secrets:
            verdict = "BLOCKED_SECRET"
            secret_count += 1
            notes.append(
                f"[BLOCKED_SECRET] {cand.candidate_id}: detected {len(secrets)} secret pattern(s)."
            )
        elif cand.action == "conflict_hold" or conflict.is_conflict:
            verdict = "CONFLICT_HOLD"
            conflict_count += 1
            reason_text = "; ".join(conflict.reasons) if conflict.reasons else "Explicit `Action: conflict_hold`."
            notes.append(f"[CONFLICT_HOLD] {cand.candidate_id}: {reason_text}")
        else:
            verdict = f"SAFE ({cand.action})"
            safe_count += 1

        rows.append((cand.candidate_id, cand.action, verdict, cand.target or "-", cand.title))

    headers = ("ID", "Action", "Audit Verdict", "Target", "Title")
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], min(len(cell), 46))

    def fmt(vals: Tuple[str, ...]) -> str:
        clipped = [v if len(v) <= 46 else v[:45] + "…" for v in vals]
        return " | ".join(clipped[i].ljust(widths[i]) for i in range(len(headers)))

    print(fmt(headers))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(fmt(row))

    print(
        f"\nAudit summary: total={len(files)}, safe={safe_count}, "
        f"conflict_hold={conflict_count}, blocked_secret={secret_count}"
    )
    if notes:
        print("\nItems requiring human attention:")
        for note in notes:
            print(f"  - {note}")
    return 0


def run_review(
    *,
    kernel_dir: Path,
    approve: Optional[str] = None,
    reject: Optional[str] = None,
    audit: bool = False,
    force_unlock: bool = False,
) -> int:
    """Audit, approve, or reject pending memory candidates."""
    if not kernel_dir.is_dir():
        print(f"ERROR: Kernel directory not found: {kernel_dir}", file=sys.stderr)
        return 1

    if audit or (approve is None and reject is None):
        return _audit_candidates(kernel_dir)

    pending_dir = kernel_dir / "inbox" / "pending"
    processed_dir = kernel_dir / "inbox" / "processed"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if reject is not None:
        cand_path, err = _resolve_candidate(pending_dir, reject)
        if cand_path is None:
            print(f"ERROR: {err}", file=sys.stderr)
            return 1
        footer = (
            "## Review Decision\n\n"
            "Status: rejected\n"
            f"Reviewed-At: {timestamp}\n"
        )
        archived = _archive_candidate(cand_path, processed_dir, footer)
        print(f"Rejected candidate `{cand_path.stem}` -> archived to {archived}")
        return 0

    assert approve is not None
    cand_path, err = _resolve_candidate(pending_dir, approve)
    if cand_path is None:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1

    cand = parse_candidate_file(cand_path)

    # Hard block secrets even with --force-unlock
    secrets = scan_secrets(cand.raw_text)
    if secrets:
        print(
            f"REFUSED: Candidate `{cand.candidate_id}` contains secret material and cannot be promoted.",
            file=sys.stderr,
        )
        return 2

    conflict = check_locked_conflict(
        kernel_dir=kernel_dir,
        target=cand.target,
        action=cand.action,
        title=cand.title,
        summary=cand.summary,
        body=cand.proposed_content,
    )
    is_locked_or_held = cand.action == "conflict_hold" or conflict.is_conflict
    if is_locked_or_held and not force_unlock:
        print(
            f"REFUSED: Candidate `{cand.candidate_id}` is protected by `conflict_hold` / `[user-locked]`.",
            file=sys.stderr,
        )
        for reason in conflict.reasons:
            print(f"  - {reason}", file=sys.stderr)
        print(
            "Manual human decision required. Re-run with `--force-unlock` only after explicit sign-off, "
            "or run `--reject` to discard.",
            file=sys.stderr,
        )
        return 2

    if not cand.target_file:
        print(f"ERROR: Candidate `{cand.candidate_id}` has no Target path.", file=sys.stderr)
        return 1

    target_path = (kernel_dir / cand.target_file).resolve()
    try:
        target_path.relative_to(kernel_dir.resolve())
    except ValueError:
        print(
            f"ERROR: Target path `{cand.target_file}` escapes kernel directory.",
            file=sys.stderr,
        )
        return 1

    _insert_into_target(
        target_path=target_path,
        section=cand.target_section,
        promoted_block=cand.proposed_content,
        candidate_id=cand.candidate_id,
        timestamp=timestamp,
    )

    footer = (
        "## Promotion Record\n\n"
        "Status: approved\n"
        f"Promoted-At: {timestamp}\n"
        f"Target: {cand.target}\n"
        f"Force-Unlock: {str(force_unlock).lower()}\n"
    )
    archived = _archive_candidate(cand_path, processed_dir, footer)
    print(f"Approved candidate `{cand.candidate_id}` -> updated {target_path}")
    print(f"Archived candidate to: {archived}")
    return 0
