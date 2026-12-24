"""CLI entrypoint (`mk`) for memory-kernel-kit."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional, Sequence

from . import __version__
from .backup_cmd import run_backup
from .constants import (
    CANDIDATE_ACTIONS,
    CANDIDATE_CONFIDENCES,
    CANDIDATE_SOURCES,
    CANDIDATE_TYPES,
    DEFAULT_MAX_ENTRY_BYTES,
)
from .doctor_cmd import run_doctor
from .init_cmd import run_init
from .list_cmd import run_list
from .propose_cmd import run_propose
from .review_cmd import run_review
from .search_cmd import run_search
from .sync_pointers_cmd import run_sync_pointers


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mk",
        description="Auditable Git + Markdown memory kernel toolkit for multi-agent workflows.",
    )
    parser.add_argument("--version", action="version", version=f"memory-kernel-kit {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. init
    p_init = subparsers.add_parser("init", help="Initialize a standard Memory Kernel skeleton.")
    p_init.add_argument("target_dir", type=Path, help="Target directory for the new Memory Kernel.")
    p_init.add_argument("--persona", default="Developer", help="Persona name for the kernel router and profile.")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing kernel files.")

    # 2. propose
    p_propose = subparsers.add_parser("propose", help="Propose a guarded candidate update into inbox/pending/.")
    p_propose.add_argument("--kernel", required=True, type=Path, help="Path to the Memory Kernel directory.")
    p_propose.add_argument("--title", required=True, help="Short descriptive title of the candidate.")
    p_propose.add_argument("--type", dest="candidate_type", required=True, choices=CANDIDATE_TYPES)
    p_propose.add_argument("--action", required=True, choices=CANDIDATE_ACTIONS)
    p_propose.add_argument("--target", required=True, help="Relative target path (optionally `path#Heading`).")
    p_propose.add_argument("--evidence", required=True, help="Verifiable evidence anchor (file:line, session:id, cmd:...).")
    p_propose.add_argument("--summary", required=True, help="Concise summary of the memory change.")
    p_propose.add_argument("--body", default="", help="Optional exact Markdown block to promote.")
    p_propose.add_argument("--source", default="conversation", choices=CANDIDATE_SOURCES)
    p_propose.add_argument("--confidence", default="medium", choices=CANDIDATE_CONFIDENCES)

    # 3. list
    p_list = subparsers.add_parser("list", help="List pending or processed memory candidates.")
    p_list.add_argument("--kernel", required=True, type=Path, help="Path to the Memory Kernel directory.")
    p_list.add_argument("--status", default="pending", choices=("pending", "processed"))

    # 4. search
    p_search = subparsers.add_parser("search", help="Search active kernel slices with lifecycle filtering.")
    p_search.add_argument("query", help="Search query string (case-insensitive).")
    p_search.add_argument("--kernel", required=True, type=Path, help="Path to the Memory Kernel directory.")
    p_search.add_argument("--scope", default="all", choices=("all", "projects", "env", "principles"))
    p_search.add_argument("--include-dormant", action="store_true", help="Include dormant and retired slices.")
    p_search.add_argument("--include-history", action="store_true", help="Include inbox/processed and archive slices.")
    p_search.add_argument("--include-pending", action="store_true", help="Include inbox/pending candidates in direct matches.")
    p_search.add_argument("-C", "--context", type=int, default=0, help="Number of surrounding context lines.")

    # 5. review
    p_review = subparsers.add_parser("review", help="Audit, approve, or reject pending candidates.")
    p_review.add_argument("--kernel", required=True, type=Path, help="Path to the Memory Kernel directory.")
    mode_group = p_review.add_mutually_exclusive_group()
    mode_group.add_argument("--approve", help="Approve and promote a pending candidate by filename or ID.")
    mode_group.add_argument("--reject", help="Reject and archive a pending candidate by filename or ID.")
    mode_group.add_argument("--audit", action="store_true", help="Audit all pending candidates for safety and conflicts.")
    p_review.add_argument(
        "--force-unlock",
        action="store_true",
        help="Explicitly override a `[user-locked]` / `conflict_hold` block during `--approve`.",
    )

    # 6. sync-pointers
    p_sync = subparsers.add_parser("sync-pointers", help="Generate thin client pointer files with byte-budget checks.")
    p_sync.add_argument("--kernel", required=True, type=Path, help="Path to the Memory Kernel directory.")
    p_sync.add_argument("--out-dir", type=Path, default=Path("."), help="Workspace directory for pointer files.")
    p_sync.add_argument(
        "--clients",
        default="claude,codex,gemini,cursor",
        help="Comma-separated list of clients (claude,codex,gemini,cursor).",
    )
    p_sync.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_ENTRY_BYTES,
        help=f"Maximum UTF-8 byte budget per router/pointer file (default {DEFAULT_MAX_ENTRY_BYTES}).",
    )
    p_sync.add_argument("--dry-run", action="store_true", help="Preview pointer files and byte budgets without writing.")

    # 7. doctor
    p_doctor = subparsers.add_parser("doctor", help="Run health, link, budget, secret, and conflict diagnostics.")
    p_doctor.add_argument("--kernel", required=True, type=Path, help="Path to the Memory Kernel directory.")
    p_doctor.add_argument(
        "--max-entry-bytes",
        type=int,
        default=DEFAULT_MAX_ENTRY_BYTES,
        help=f"Maximum allowed UTF-8 byte size for AGENTS.md (default {DEFAULT_MAX_ENTRY_BYTES}).",
    )

    # 8. backup
    p_backup = subparsers.add_parser("backup", help="Create a verified git bundle backup with honest 3-stage status.")
    p_backup.add_argument("--kernel", required=True, type=Path, help="Path to the Git-backed Memory Kernel directory.")
    p_backup.add_argument("--dest", required=True, type=Path, help="Destination directory for bundle backups.")
    p_backup.add_argument("--state-dir", type=Path, default=None, help="Directory for lockfile and status.json.")
    p_backup.add_argument("--keep-days", type=int, default=14, help="Keep all bundles newer than N days.")
    p_backup.add_argument("--keep-newest", type=int, default=3, help="Always keep at least the newest N bundles.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        return run_init(target_dir=args.target_dir, persona=args.persona, force=args.force)

    if args.command == "propose":
        return run_propose(
            kernel_dir=args.kernel,
            title=args.title,
            candidate_type=args.candidate_type,
            action=args.action,
            target=args.target,
            evidence=args.evidence,
            summary=args.summary,
            body=args.body,
            source=args.source,
            confidence=args.confidence,
        )

    if args.command == "list":
        return run_list(kernel_dir=args.kernel, status=args.status)

    if args.command == "search":
        return run_search(
            query=args.query,
            kernel_dir=args.kernel,
            scope=args.scope,
            include_dormant=args.include_dormant,
            include_history=args.include_history,
            include_pending=args.include_pending,
            context_lines=args.context,
        )

    if args.command == "review":
        return run_review(
            kernel_dir=args.kernel,
            approve=args.approve,
            reject=args.reject,
            audit=args.audit,
            force_unlock=args.force_unlock,
        )

    if args.command == "sync-pointers":
        return run_sync_pointers(
            kernel_dir=args.kernel,
            out_dir=args.out_dir,
            clients_csv=args.clients,
            max_bytes=args.max_bytes,
            dry_run=args.dry_run,
        )

    if args.command == "doctor":
        return run_doctor(kernel_dir=args.kernel, max_entry_bytes=args.max_entry_bytes)

    if args.command == "backup":
        return run_backup(
            kernel_dir=args.kernel,
            dest_dir=args.dest,
            state_dir=args.state_dir,
            keep_days=args.keep_days,
            keep_newest=args.keep_newest,
        )

    parser.error(f"Unknown command: {args.command}")
    return 2
