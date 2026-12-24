# Memory Candidate Template

Copy this file into `inbox/pending/YYYY-MM-DD-<short-slug>.md` when proposing a durable memory update.

```yaml
Type: fact | lesson | preference | environment | policy
Source: session-YYYY-MM-DD | commit:<hash> | pr:<num> | manual-note
Confidence: high | medium | low
Action: merge | override | conflict_hold
Target: <relative path and section heading, e.g. operating_principles.md#Engineering Workflow>
Evidence: <verifiable command output, test name, commit hash, or explicit rationale>
```

## Proposed Content

Write the exact, minimal Markdown block to be merged, replaced, or held for review.

## Review Notes

- Keep one atomic claim or rule per candidate file.
- If `Target` overlaps any `[user-locked]` section, `Action` MUST be set to `conflict_hold`. Do not auto-apply.
- Never include secrets, tokens, real personal identifiers, or unverified speculation.
