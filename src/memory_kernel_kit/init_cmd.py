"""Implementation of `mk init`."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List


def _build_skeleton_files(persona: str, today: str) -> Dict[str, str]:
    return {
        "AGENTS.md": f"""# {persona} — Memory Kernel Router

Single source of truth for durable preferences, environment facts, active projects, and engineering decisions.
Keep this router lean (`<= 8192` bytes) so every AI client maintains high prompt-cache hit rates.

## Core Directives

1. **Evidence first**: Lead with verified facts, file paths, or command output; mark unverified claims `pending-verification`.
2. **Respect `[user-locked]` boundaries**: Never silently edit or override a `[user-locked]` section. Route conflicts to `inbox/pending/` with `Action: conflict_hold`.
3. **Propose before mutating**: Automated writes must enter `inbox/pending/` via `mk propose` and wait for human sign-off (`mk review`).
4. **Never store secrets**: Do not commit tokens, API keys, private keys, or raw passwords into this kernel.

## Routing Table

| File | Scope | Read When |
| --- | --- | --- |
| `profile.md` | Persona, preferences, and `[user-locked]` hard constraints | Starting any design, review, or coding session |
| `operating_principles.md` | Collaboration habits, review gates, memory governance | Making tradeoffs or triaging memory candidates |
| `environment.md` | Workstations, toolchains, test commands (synthetic defaults) | Running builds, benchmarks, or ops checks |
| `projects/current.md` | Active project roadmap, milestones, open decisions | Planning work or reviewing PRs |
| `tools/README.md` | Client integration pointers and helper tool notes | Wiring Claude Code, Codex CLI, Gemini, or Cursor |
| `decisions/README.md` | Architecture decision records (ADRs) | Auditing past architectural choices |
| `inbox/template.md` | Standard candidate schema | Proposing a new memory update |
| `inbox/pending/` | Unreviewed candidates awaiting human sign-off | Running `mk review --audit` |

## Promotion Protocol

- `merge`: Appends verified incremental knowledge to an unlocked slice.
- `override`: Replaces stale, unlocked configuration once evidence confirms the change.
- `conflict_hold`: Mandatory stop whenever a proposal touches `[user-locked]` content or contradicts verified policy.
""",
        "profile.md": f"""Status: active
Updated: {today}

# Profile — {persona}

- **Persona**: {persona}
- **Role**: Software / Systems Engineer
- **Timezone**: UTC

## Working Preferences

- Keep explanations concise, evidence-backed, and directly actionable.
- Prefer small, reviewable diffs with automated regression tests.

## [user-locked] Hard Engineering Constraints

> **LOCKED**: Automated tooling must never silently modify, relax, or override any rule in this section. Proposals touching these rules must enter `inbox/pending/` with `Action: conflict_hold`.

- **Zero Secrets in Git**: Never commit API tokens, private keys, or credentials to any memory file.
- **License Baseline**: Keep core open-source dependencies compatible with `MIT OR Apache-2.0`.
- **Reproducible Verification**: Do not claim tests passed without running the command and recording evidence.
""",
        "operating_principles.md": f"""Status: active
Updated: {today}

# Operating Principles

## Communication & Reasoning

- **Conclusion first**: Lead with the recommendation or root cause, then provide supporting evidence.
- **Preserve technical detail**: Remove filler without dropping constraints, failure modes, or exact commands.

## Memory Governance

- Store durable facts, recurring lessons, and verified constraints — never transient scratch notes or secrets.
- Every automated memory proposal enters `inbox/pending/` with an auditable `Evidence` anchor.
- Respect `[user-locked]` boundaries unconditionally; require human sign-off before changing locked rules.
- Archive completed or inactive project slices by setting `Status: dormant` or `Status: retired` in the top 15 lines.
""",
        "environment.md": f"""Status: active
Updated: {today}

# Environment

> Replace these RFC 5737 synthetic placeholders with your own sanitized host and toolchain details.

## Primary Workstation

- **Hostname**: `workstation.example.invalid`
- **Address**: `203.0.113.10` (RFC 5737 documentation placeholder)
- **Default Shell**: `zsh` / `bash`

## Toolchain Defaults

- **Python**: `python3` (`>= 3.9`)
- **Version Control**: `git` (bundle backups via `mk backup`)
""",
        "projects/current.md": f"""Status: active
Updated: {today}

# Current Projects

## Active Focus

- **Primary Initiative**: Define your current milestones, constraints, and verification commands here.

## Open Decisions

1. Record open architectural questions with links to `decisions/` once resolved.
""",
        "tools/README.md": f"""Status: reference
Updated: {today}

# Tool Integrations

Use `mk sync-pointers --kernel <kernel_dir> --out-dir <workspace_dir>` to generate thin client pointer files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`) pointing back to this kernel.
""",
        "decisions/README.md": f"""Status: reference
Updated: {today}

# Architecture Decision Records

Store durable technical decisions as dated Markdown files (`YYYY-MM-DD-topic.md`) with `Status: active` or `Status: retired` in the first 15 lines.
""",
        "inbox/template.md": """# Memory Candidate Template

Copy this file into `inbox/pending/YYYY-MM-DD-<short-slug>.md` or run `mk propose`.

```yaml
Type: profile | preference | environment | project | decision | reference
Source: conversation | file | tool-check | user-explicit
Confidence: high | medium | low
Action: merge | override | conflict_hold
Target: <relative path and optional heading, e.g. operating_principles.md#Memory Governance>
Evidence: <verifiable anchor: file:line, session:<id>, cmd:<exit0>, or quoted user statement>
```

## Summary

One-to-three sentence summary of the proposed durable update.

## Proposed Content

Write the exact, minimal Markdown block to be merged, replaced, or held for review.

## Review Notes

- Keep one atomic claim or rule per candidate file.
- If `Target` overlaps any `[user-locked]` section, `Action` MUST be `conflict_hold`.
- Never include secrets, tokens, or unverified speculation.
""",
    }


def run_init(target_dir: Path, persona: str = "Developer", force: bool = False) -> int:
    """Initialize a standard Memory Kernel directory structure."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    skeleton = _build_skeleton_files(persona=persona, today=today)

    existing_conflicts: List[str] = []
    if target_dir.exists() and not force:
        for rel_path in skeleton:
            if (target_dir / rel_path).exists():
                existing_conflicts.append(rel_path)
    if existing_conflicts:
        print(
            f"ERROR: Target directory `{target_dir}` already contains kernel file(s): "
            f"{', '.join(existing_conflicts)}. Re-run with --force to overwrite."
        )
        return 1

    for rel_dir in ("projects", "tools", "decisions", "inbox/pending", "inbox/processed"):
        (target_dir / rel_dir).mkdir(parents=True, exist_ok=True)

    for keep_rel in ("inbox/pending/.gitkeep", "inbox/processed/.gitkeep"):
        keep_path = target_dir / keep_rel
        if not keep_path.exists():
            keep_path.write_text("", encoding="utf-8")

    created: List[str] = []
    for rel_path, content in skeleton.items():
        full_path = target_dir / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")
        created.append(rel_path)

    agents_bytes = (target_dir / "AGENTS.md").stat().st_size
    print(f"Initialized Memory Kernel at: {target_dir.resolve()}")
    print(f"Persona: {persona}")
    print(f"Router size: {agents_bytes} bytes (budget <= 8192 bytes)")
    print(f"Created {len(created)} files: {', '.join(created)}")
    return 0
