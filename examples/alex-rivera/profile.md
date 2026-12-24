# Profile — Alex Rivera (Fictional Example)

- **Name**: Alex Rivera (fictional persona)
- **Location / Timezone**: Vancouver, BC, Canada (`America/Vancouver`, UTC-8 / UTC-7 DST)
- **Role**: Independent open-source systems engineer
- **Primary Project**: `ferrumq` — a bounded, crash-safe async task queue written in Rust
- **Contact (synthetic)**: `alex@example.invalid`

## Working Preferences

- Prefer explicit error types (`thiserror`) inside library crates and contextual error reports at CLI boundaries.
- Favor small, single-purpose pull requests with reproducible benchmark baselines.
- Write documentation in plain, direct English with copy-pasteable commands.
- Keep local build scripts POSIX-compatible (`sh`) when trivial.

## [user-locked] Hard Engineering Constraints

> **LOCKED**: Do not auto-modify, relax, or override any rule in this section. Any candidate touching these rules must be written to `inbox/pending/` with `Action: conflict_hold` for explicit human sign-off.

- **Minimum Supported Rust Version (MSRV)**: `1.82.0`. Bumping MSRV requires a minor release note and manual maintainer approval.
- **Unsafe Code Policy**: `#![forbid(unsafe_code)]` at the `ferrumq-core` crate root. Zero exceptions without an RFC approved by the maintainer.
- **License**: Dual-licensed `MIT OR Apache-2.0`. Do not introduce GPL, LGPL, or AGPL dependencies into the core dependency graph.
- **Zero Telemetry**: `ferrumq` libraries and CLI binaries must never emit outbound network telemetry or analytics.

## Public Communication Tone

- Calm, technical, and transparent about limitations and tradeoffs.
- Cite concrete reproduction steps and versions rather than vague impressions.
- Acknowledge external contributors explicitly in changelog entries.
