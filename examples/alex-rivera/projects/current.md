Status: active
Updated: 2026-12-20
Project: ferrumq

# Current Project — `ferrumq`

`ferrumq` is a fictional, embeddable Rust async task queue designed for bounded memory usage, crash-safe write-ahead logging (WAL), and deterministic shutdown.

## Active Focus (`v0.6.x`)

- **Graceful worker drain**: Ensure in-flight tasks finish or re-queue cleanly on `SIGTERM` without losing ack state.
- **WAL segment compaction**: Reduce background disk amplification when retention windows expire under steady write load.
- **Backpressure metrics**: Expose queue depth, lease expiry count, and fsync latency histograms via an optional `metrics` feature flag.

## Milestones

| Milestone | Target | State | Notes |
| --- | --- | --- | --- |
| `v0.6.0-rc1` | 2027-01-15 | In progress | Drain protocol tests passing on `devbox.example.invalid` |
| WAL compaction RFC | 2027-01-22 | Drafting | Comparing copy-on-write rewrite vs. checkpoint rotation |
| `v0.6.0` stable | 2027-02-05 | Planned | Requires 24h soak run on `bench.example.invalid` |

## Open Technical Decisions

1. **Lease renewal jitter**: Decide between fixed ±10% jitter vs. deterministic hash-based offset per worker ID to prevent thundering herds after runner restarts.
2. **Default fsync batching window**: Current default is `2ms`; evaluate `5ms` on NVMe with power-loss recovery tests before changing.

## Verification Baseline

- Unit and integration suite: `cargo nextest run --workspace`
- MSRV check (locked at `1.82.0` in `profile.md`): `cargo +1.82.0 check --workspace --all-features`
- Benchmark suite: `cargo bench -p ferrumq-core --bench queue_latency`
