"""Implementation of `mk list`."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from .models import Candidate, parse_candidate_file


def _truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: max(1, width - 1)] + "…"


def run_list(kernel_dir: Path, status: str = "pending") -> int:
    """List pending or processed memory candidates in a formatted table."""
    if not kernel_dir.is_dir():
        print(f"ERROR: Kernel directory not found: {kernel_dir}", file=sys.stderr)
        return 1

    folder = kernel_dir / "inbox" / status
    if not folder.is_dir():
        print(f"No `{status}` candidate directory found at: {folder}")
        return 0

    files = sorted(folder.glob("*.md"))
    if not files:
        print(f"No {status} candidates in {folder}.")
        return 0

    candidates: List[Candidate] = [parse_candidate_file(p) for p in files]

    headers = ["ID", "Date", "Action", "Target", "Title"]
    if status == "processed":
        headers.insert(3, "Status")

    rows: List[List[str]] = []
    for cand in candidates:
        row = [
            _truncate(cand.candidate_id, 42),
            cand.date,
            cand.action,
            _truncate(cand.target or "-", 38),
            _truncate(cand.title, 44),
        ]
        if status == "processed":
            row.insert(3, cand.status)
        rows.append(row)

    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join("-" * widths[i] for i in range(len(headers)))
    print(header_line)
    print(sep_line)
    for row in rows:
        print(" | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))

    conflict_count = sum(1 for c in candidates if c.action == "conflict_hold")
    print(f"\nTotal {status} candidates: {len(candidates)}", end="")
    if status == "pending":
        print(f" (conflict_hold: {conflict_count})")
    else:
        print()
    return 0
