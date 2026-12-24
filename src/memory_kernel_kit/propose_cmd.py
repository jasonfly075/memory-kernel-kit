"""Implementation of `mk propose`."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .constants import DEFAULT_DEDUP_THRESHOLD
from .guards import (
    check_locked_conflict,
    find_duplicate_pending,
    scan_secrets,
    validate_evidence_anchor,
)
from .models import render_candidate_markdown, slugify


def run_propose(
    *,
    kernel_dir: Path,
    title: str,
    candidate_type: str,
    action: str,
    target: str,
    evidence: str,
    summary: str,
    body: str = "",
    source: str = "conversation",
    confidence: str = "medium",
    dedup_threshold: float = DEFAULT_DEDUP_THRESHOLD,
) -> int:
    """Validate guards and write a candidate file into `inbox/pending/`."""
    if not kernel_dir.is_dir():
        print(f"ERROR: Kernel directory not found: {kernel_dir}", file=sys.stderr)
        return 1

    # 1. Secret Guard across all user-supplied fields
    combined_payload = "\n".join([title, target, evidence, summary, body])
    secret_findings = scan_secrets(combined_payload)
    if secret_findings:
        print("ERROR: Secret Guard blocked this proposal. Sensitive material detected:", file=sys.stderr)
        for finding in secret_findings:
            print(
                f"  - rule={finding.rule} snippet={finding.redacted}",
                file=sys.stderr,
            )
        print("Remove all tokens, credentials, and private keys before retrying.", file=sys.stderr)
        return 2

    # 2. Evidence Anchor Guard
    ev_ok, ev_error = validate_evidence_anchor(evidence)
    if not ev_ok:
        print(f"ERROR: Evidence Anchor Guard rejected proposal: {ev_error}", file=sys.stderr)
        return 2

    pending_dir = kernel_dir / "inbox" / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)

    # 3. Pending Deduplication Guard
    dup = find_duplicate_pending(
        pending_dir=pending_dir,
        target=target,
        title=title,
        summary=summary,
        body=body,
        threshold=dedup_threshold,
    )
    if dup is not None:
        print(
            "ERROR: Duplicate pending candidate detected — proposal rejected to prevent inbox spam.\n"
            f"  Existing: {dup.existing_path.name} (title: {dup.existing_title}, similarity={dup.similarity:.2f})",
            file=sys.stderr,
        )
        return 3

    # 4. [user-locked] Conflict Escalation Guard
    effective_action = action.lower()
    escalated_from: Optional[str] = None
    conflict = check_locked_conflict(
        kernel_dir=kernel_dir,
        target=target,
        action=effective_action,
        title=title,
        summary=summary,
        body=body,
    )
    if conflict.is_conflict and effective_action != "conflict_hold":
        escalated_from = effective_action
        effective_action = "conflict_hold"

    now = datetime.now(timezone.utc)
    date_prefix = now.strftime("%Y-%m-%d")
    created_utc = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    base_name = f"{date_prefix}-{effective_action.replace('_', '-')}-{slugify(title)}"
    candidate_path = pending_dir / f"{base_name}.md"
    suffix = 2
    while candidate_path.exists():
        candidate_path = pending_dir / f"{base_name}-{suffix}.md"
        suffix += 1

    content = render_candidate_markdown(
        title=title,
        candidate_type=candidate_type,
        source=source,
        confidence=confidence,
        action=effective_action,
        target=target,
        evidence=evidence,
        summary=summary,
        body=body,
        created_utc=created_utc,
        escalated_from=escalated_from,
        conflict_reasons=conflict.reasons if conflict.is_conflict else None,
    )
    candidate_path.write_text(content, encoding="utf-8")

    if escalated_from:
        print(
            f"WARNING: [user-locked] conflict detected! Automatically escalated Action "
            f"from `{escalated_from}` to `conflict_hold`."
        )
        for reason in conflict.reasons:
            print(f"  - {reason}")

    print(f"Created candidate: {candidate_path}")
    print(f"  ID:     {candidate_path.stem}")
    print(f"  Action: {effective_action}")
    print(f"  Target: {target}")
    return 0
