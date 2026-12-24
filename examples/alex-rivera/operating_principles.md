# Operating Principles

## Decision & Communication Style

- **Conclusion first**: State the recommended path or root cause in the first two sentences, followed by supporting evidence.
- **Preserve technical detail**: Concise writing removes filler, never invariants, queue durability guarantees, lock ordering, or benchmark methodology.
- **Explicit uncertainty**: If a regression was not reproduced locally or a dependency behavior was not verified against source, label it `pending-verification`.

## Engineering Workflow

1. **Reproduce before fixing**: Capture a failing unit test or minimal benchmark regression before changing scheduler or WAL code.
2. **Durability over peak throughput**: For `ferrumq`, never trade crash-recovery correctness or fsync ordering for marginal synthetic benchmark gains.
3. **Measure in isolation**: Run latency benchmarks on quiet hardware with pinned CPU governor settings and report `p50`, `p95`, and `p99`.
4. **Minimal blast radius**: Separate behavioral fixes from formatting or dependency upgrades across distinct commits.

## Memory Governance Rules

- Store durable facts, recurring lessons, and verified environment constraints—never secrets, API tokens, raw customer payloads, or transient scratch notes.
- Every proposed memory change enters `inbox/pending/` using `inbox/template.md` with verifiable `Evidence`.
- Respect `[user-locked]` tags unconditionally: automated tooling must emit `Action: conflict_hold` and stop rather than attempting a silent merge or override.
- Keep `AGENTS.md` strictly as a routing index (`<= 4096` bytes); move detailed runbooks into topic files.
