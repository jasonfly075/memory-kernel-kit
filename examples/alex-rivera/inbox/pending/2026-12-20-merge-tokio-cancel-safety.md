# Candidate: Document `tokio::select!` Cancellation Safety Lesson

```yaml
Type: lesson
Source: session-2026-12-20
Confidence: high
Action: merge
Target: operating_principles.md#Engineering Workflow
Evidence: Reproduced dropped-lease bug in synthetic test `worker_drain_select_cancel_safety` where an in-flight WAL append future was polled inside `tokio::select!` without being pinned across loop iterations.
```

## Proposed Content

Append this bullet under `## Engineering Workflow`:

- **Pin non-cancel-safe futures outside `select!` loops**: In `ferrumq` worker loops, never construct a WAL append or lease-commit future inline inside `tokio::select!`. Spawn or pin it explicitly so a `SIGTERM` branch cannot drop a partially written frame.

## Review Notes

- Safe incremental addition to an unlocked section (`operating_principles.md`).
- Does not conflict with any `[user-locked]` rule in `profile.md`.
