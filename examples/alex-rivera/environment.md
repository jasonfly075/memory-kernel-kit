# Environment (Synthetic RFC 5737 / Example-Only)

All hosts, IP addresses (RFC 5737 documentation ranges), and domains (`.example.invalid`) below are completely fictional placeholders.

## Primary Workstation

- **Hostname**: `devbox.example.invalid`
- **Address**: `203.0.113.10` (RFC 5737 `TEST-NET-3`)
- **OS**: Linux (64-bit, rolling developer image)
- **CPU / RAM**: 16-core x86_64, 64 GiB ECC RAM
- **Primary Disk**: NVMe SSD mounted at `/srv/work`

## Companion Test Hosts

| Hostname | Address (RFC 5737) | Role | Notes |
| --- | --- | --- | --- |
| `bench.example.invalid` | `198.51.100.10` | Dedicated latency benchmark box | Quiet host, `perf` enabled for `ferrumq` Criterion runs |
| `ci.example.invalid` | `203.0.113.5` | Self-hosted CI runner | Runs `cargo nextest`, MSRV checks, and `cargo audit` |

## Rust Toolchain & Build Settings

- **Default Toolchain**: `rustc 1.84.0` (MSRV check runs separately on `1.82.0` per `profile.md`)
- **Cargo Cache Directory**: `/srv/work/.cargo-cache`
- **Test Runner**: `cargo nextest run --workspace`
- **Lint Gate**: `cargo clippy --workspace --all-targets -- -D warnings`
- **Doc Gate**: `RUSTDOCFLAGS="-D warnings" cargo doc --no-deps --workspace`

## Network & Storage Hygiene

- Never commit SSH keys, registry tokens, or `.env` files into any repository or memory file.
- Use isolated temporary directories inside `/srv/work/tmp` for WAL crash-recovery fault-injection tests.
