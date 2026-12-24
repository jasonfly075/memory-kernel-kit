# Alex Rivera — Memory Kernel Router

Fictional reference workspace for an independent systems engineer in Vancouver, Canada maintaining `ferrumq` (an open-source Rust async task queue). All names, hosts, domains, and RFC 5737 IP addresses are strictly synthetic.

## Core Directives

1. **Answer with evidence first**: Lead with concrete findings, exact file paths, or benchmark numbers; keep prose tight.
2. **Respect `[user-locked]` boundaries**: Never auto-overwrite or silently edit any section marked `[user-locked]`. Route conflicting proposals to `inbox/pending/` with `Action: conflict_hold`.
3. **Verify before asserting**: Do not fabricate benchmark outputs, crate versions, or host specs. Mark unverified claims `pending-verification`.
4. **Keep this router lean**: Target `<= 4096` bytes. Detailed policies belong in the routed files below.

## Routing Table

| File | Scope | Read When |
| --- | --- | --- |
| `profile.md` | Identity, stack preferences, `[user-locked]` hard constraints | Starting any design, review, or refactoring session |
| `operating_principles.md` | Collaboration habits, review gates, memory promotion rules | Making tradeoffs, running code reviews, or triaging inbox |
| `environment.md` | Synthetic dev hosts (`devbox.example.invalid`), toolchains, CI | Running builds, benchmarks, or deployment scripts |
| `projects/current.md` | Active `ferrumq` roadmap, milestones, open architectural decisions | Planning work or reviewing PRs touching `ferrumq` |
| `inbox/template.md` | Candidate schema (`Type`, `Source`, `Confidence`, `Action`, `Target`, `Evidence`) | Proposing a new memory update |
| `inbox/pending/` | Unreviewed candidate memory updates awaiting human approval | Weekly memory review or conflict triage |

## Promotion Protocol

- Proposed facts enter `inbox/pending/` as standalone Markdown files following `inbox/template.md`.
- `merge`: Appends verified incremental knowledge to an unlocked section.
- `override`: Replaces stale, unlocked configuration or facts once evidence confirms the change.
- `conflict_hold`: Mandatory stop whenever a candidate touches a `[user-locked]` section or contradicts verified policy. Human sign-off required before any edit.
