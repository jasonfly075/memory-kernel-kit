# Candidate: Update Default Rust Toolchain and Cargo Cache Path

```yaml
Type: environment
Source: manual-note
Confidence: high
Action: override
Target: environment.md#Rust Toolchain & Build Settings
Evidence: Verified on `devbox.example.invalid` (203.0.113.10) after planned toolchain maintenance: `rustc --version` now reports `1.85.0`, and the shared build cache was relocated to `/srv/cache/cargo` to keep `/srv/work` snapshots small.
```

## Proposed Content

Replace these two lines under `## Rust Toolchain & Build Settings`:

- **Default Toolchain**: `rustc 1.85.0` (MSRV check remains locked at `1.82.0` per `profile.md`)
- **Cargo Cache Directory**: `/srv/cache/cargo`

## Review Notes

- Targets an unlocked operational setting in `environment.md`.
- Explicitly preserves the `[user-locked]` MSRV `1.82.0` policy from `profile.md`.
