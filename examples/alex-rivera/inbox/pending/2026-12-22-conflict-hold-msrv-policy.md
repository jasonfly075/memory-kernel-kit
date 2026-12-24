# Candidate: Bump MSRV to 1.85.0 (BLOCKED — User-Locked Conflict)

```yaml
Type: policy
Source: session-2026-12-22
Confidence: medium
Action: conflict_hold
Target: profile.md#[user-locked] Hard Engineering Constraints
Evidence: Upstream dev dependency `synth-trace 0.9.0` requested Rust `1.85.0` in a trial branch, which conflicts with the human-locked MSRV `1.82.0` rule in `profile.md`.
```

## Proposed Content

*(Held — do not apply automatically.)*

Propose updating **Minimum Supported Rust Version (MSRV)** from `1.82.0` to `1.85.0`.

## Conflict Explanation & Required Human Decision

- `profile.md` marks **Minimum Supported Rust Version (MSRV): `1.82.0`** as `[user-locked]`.
- Automated promotion tooling **MUST NOT** modify or override this section.
- **Options for Alex Rivera (maintainer)**:
  1. Reject this candidate and pin `synth-trace` to its `1.82.0`-compatible release.
  2. Explicitly unlock the rule, update `profile.md` manually, and document the MSRV bump in the next minor release notes.
