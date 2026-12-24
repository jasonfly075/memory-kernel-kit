"""Implementation of `mk search`."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .constants import DORMANT_STATUSES
from .guards import iter_markdown_files
from .models import Candidate, parse_candidate_file, parse_slice_status


def _in_scope(rel_posix: str, scope: str) -> bool:
    if scope == "all":
        return True
    if scope == "projects":
        return rel_posix.startswith("projects/")
    if scope == "env":
        return rel_posix == "environment.md" or rel_posix.startswith("tools/")
    if scope == "principles":
        return (
            rel_posix in {"AGENTS.md", "profile.md", "operating_principles.md"}
            or rel_posix.startswith("decisions/")
        )
    return True


def _is_history_path(rel_posix: str) -> bool:
    return (
        rel_posix.startswith("inbox/processed/")
        or rel_posix.startswith("archive/")
        or rel_posix.startswith("history/")
    )


def _index_pending_by_target(kernel_dir: Path) -> Dict[str, List[Candidate]]:
    pending_dir = kernel_dir / "inbox" / "pending"
    index: Dict[str, List[Candidate]] = defaultdict(list)
    if not pending_dir.is_dir():
        return index
    for md_path in sorted(pending_dir.glob("*.md")):
        cand = parse_candidate_file(md_path)
        if cand.target_file:
            index[cand.target_file].append(cand)
    return index


def _merge_context_ranges(match_indices: Sequence[int], total_lines: int, context: int) -> List[Tuple[int, int]]:
    ranges: List[Tuple[int, int]] = []
    for idx in match_indices:
        start = max(0, idx - context)
        end = min(total_lines - 1, idx + context)
        if ranges and start <= ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], end))
        else:
            ranges.append((start, end))
    return ranges


def run_search(
    *,
    query: str,
    kernel_dir: Path,
    scope: str = "all",
    include_dormant: bool = False,
    include_history: bool = False,
    include_pending: bool = False,
    context_lines: int = 0,
) -> int:
    """Search kernel Markdown slices with lifecycle status filtering and pending warnings."""
    if not kernel_dir.is_dir():
        print(f"ERROR: Kernel directory not found: {kernel_dir}", file=sys.stderr)
        return 1

    needle = query.strip().lower()
    if not needle:
        print("ERROR: Search query cannot be empty.", file=sys.stderr)
        return 1

    pending_by_target = _index_pending_by_target(kernel_dir)
    matched_files = 0
    total_hits = 0
    skipped_dormant = 0

    for md_path in iter_markdown_files(kernel_dir):
        rel_posix = md_path.relative_to(kernel_dir).as_posix()

        if not include_pending and rel_posix.startswith("inbox/pending/"):
            continue
        if not include_history and _is_history_path(rel_posix):
            continue
        if not _in_scope(rel_posix, scope):
            continue

        text = md_path.read_text(encoding="utf-8")
        status = parse_slice_status(text, max_lines=15)
        if not include_dormant and status in DORMANT_STATUSES:
            skipped_dormant += 1
            continue

        lines = text.splitlines()
        hit_indices = [i for i, line in enumerate(lines) if needle in line.lower()]
        if not hit_indices:
            continue

        matched_files += 1
        total_hits += len(hit_indices)
        hit_set = set(hit_indices)
        ranges = _merge_context_ranges(hit_indices, len(lines), max(0, context_lines))

        print(f"=== {rel_posix} [Status: {status}] ===")
        for r_idx, (start, end) in enumerate(ranges):
            if r_idx > 0:
                print("  ---")
            for ln_idx in range(start, end + 1):
                marker = ">" if ln_idx in hit_set else " "
                print(f"{marker} L{ln_idx + 1}: {lines[ln_idx]}")

        pending_refs = pending_by_target.get(rel_posix, [])
        for cand in pending_refs:
            print(
                f"⚠️ [Pending Candidate] {cand.path.name} "
                f"(Action: {cand.action}, Target: {cand.target}) — {cand.title}"
            )
        print()

    if matched_files == 0:
        print(f"No matches found for `{query}` in scope `{scope}`.")
    else:
        print(f"Summary: {total_hits} match(es) across {matched_files} file(s) (scope={scope}).")

    if skipped_dormant > 0 and not include_dormant:
        print(
            f"Note: {skipped_dormant} dormant/retired slice(s) filtered out by default "
            "(pass --include-dormant to search them)."
        )
    return 0
