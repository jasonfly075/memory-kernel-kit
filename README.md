# memory-kernel-kit

> **Auditable Git + Markdown memory kernel for multi-agent AI workflows — zero runtime dependencies, human-in-the-loop governance, and verifiable disaster recovery.**
>
> **[中文文档 (Chinese Documentation) ↓](#中文文档)**

`memory-kernel-kit` (`mk`) solves **memory split-brain** and **opaque vector-store poisoning** when you work across multiple AI coding agents — **Claude Code**, **Codex CLI**, **Gemini / Antigravity**, **Cursor**, and headless background agents.

Instead of scattering mutable facts across proprietary SaaS memory panes or un-auditable embedding databases, `memory-kernel-kit` keeps **one local Git-tracked Markdown repository** as the **Single Source of Truth**. Every client holds only a tiny **thin pointer** (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`), and every automated memory write must pass through an auditable `inbox/pending/` staging queue guarded by secret scanning, evidence anchors, deduplication, and `[user-locked]` conflict escalation.

---

## Why an Auditable Markdown Kernel Instead of a Black-Box Vector DB?

| Failure Mode in Multi-Agent Setups | Black-Box Vector / SaaS Memory | `memory-kernel-kit` (Git + Markdown SSOT) |
| --- | --- | --- |
| **Cross-client split-brain** | Claude, Codex, Gemini, and Cursor each hold divergent private memories | One Git repo (`AGENTS.md` router) + thin client pointers (`mk sync-pointers`) |
| **Silent hallucination poisoning** | Unverified guesses get embedded and re-injected forever | All automated writes stage in `inbox/pending/` with mandatory `Evidence` anchors |
| **Overwriting human invariants** | Agents quietly relax MSRV, license, or safety rules | `[user-locked]` blocks auto-escalate proposals to `conflict_hold`; `mk review --approve` hard-refuses without `--force-unlock` |
| **Prompt-cache thrashing** | Bloated system prompts invalidate prefix caches | Hard byte-budget gate (`<= 8192` bytes by default) on `AGENTS.md` and client pointers |
| **Stale context pollution** | Old project memories keep hijacking semantic search | First-15-line `Status: active \| dormant \| retired` lifecycle header filters out stale slices by default |
| **Secret leakage** | Tokens or passwords silently memorized into cloud vectors | Hard **Secret Guard** blocks `Bearer`, `sk-`, `ghp_`, `AIza`, PEM private keys, `password=`, `api_key=` at proposal & doctor time |
| **Opaque backups** | "Synced to cloud" assumed with no cryptographic proof | `flock` + `git fsck --full` + atomic `git bundle verify` + SHA-256 + honest 3-stage `status.json` |

---

## Architecture & Candidate Lifecycle

```mermaid
flowchart LR
    subgraph Clients["AI Clients (Thin Pointers <= 8192 B)"]
        C1["Claude Code\nCLAUDE.md"]
        C2["Codex CLI\nAGENTS.md"]
        C3["Gemini / AGY\nGEMINI.md"]
        C4["Cursor\n.cursorrules"]
    end

    subgraph Kernel["Memory Kernel (Git + Markdown SSOT)"]
        R["AGENTS.md\nLean Router"]
        S["Stable Slices\nprofile.md [user-locked]\noperating_principles.md\nenvironment.md\nprojects/current.md"]
        G["mk propose Guards\n1. Secret Guard\n2. Evidence Anchor\n3. Pending Dedup\n4. [user-locked] Escalation"]
        P["inbox/pending/\nmerge | override | conflict_hold"]
        H["mk review\n--audit / --approve / --reject"]
        A["inbox/processed/\nApproved & Rejected Audit Trail"]
    end

    subgraph DR["Disaster Recovery"]
        B["mk backup\nflock + git fsck + git bundle verify\nSHA-256 + Honest 3-Stage status.json"]
    end

    C1 & C2 & C3 & C4 -->|read-only pointer| R
    R --> S
    Clients -->|propose durable fact| G
    G -->|pass guards| P
    P --> H
    H -->|SAFE or --force-unlock| S
    H -->|archive record| A
    Kernel --> B
```

---

## Three-State Conflict Arbitration & `[user-locked]` Protection

Every memory candidate carries one of three explicit actions:

1. **`merge`** — Appends verified incremental knowledge (e.g., a new debugging lesson or workflow rule) to an unlocked target slice.
2. **`override`** — Replaces stale, unlocked operational facts (e.g., an upgraded toolchain version or cache path in `environment.md`).
3. **`conflict_hold`** — Mandatory human circuit-breaker. Triggered whenever:
   - A proposal explicitly targets a `[user-locked]` heading, OR
   - A proposal requests `override` against any file containing a `[user-locked]` block, OR
   - A proposal's title, summary, or body overlaps protected keywords from a `[user-locked]` section.

Even if an agent calls `mk propose --action override ...`, `memory-kernel-kit` **automatically escalates** the written candidate to `Action: conflict_hold`, emits a clear warning, and records the conflict rationale. Downstream, `mk review --approve` **hard-refuses** (exit code `2`) to promote any `conflict_hold` or `[user-locked]` candidate unless a human explicitly passes `--force-unlock`.

---

## 60-Second Quickstart (Using `examples/alex-rivera`)

`memory-kernel-kit` requires **Python 3.9+** and **zero third-party runtime dependencies**.

```bash
# 1. Clone and install (or run directly with PYTHONPATH=src)
git clone https://github.com/jasonfly075/memory-kernel-kit.git
cd memory-kernel-kit
pip install -e . --no-build-isolation
```

Run against the bundled fictional workspace [`examples/alex-rivera/`](examples/alex-rivera/):

```bash
# 2. Health check: core structure, AGENTS.md byte budget, relative links, secrets, conflicts
PYTHONPATH=src python3 -m memory_kernel_kit doctor --kernel examples/alex-rivera

# 3. Audit all pending candidates (identifies 2 SAFE candidates and 1 CONFLICT_HOLD)
PYTHONPATH=src python3 -m memory_kernel_kit review --kernel examples/alex-rivera --audit

# 4. List pending candidates in tabular format
PYTHONPATH=src python3 -m memory_kernel_kit list --kernel examples/alex-rivera

# 5. Search active slices (automatically surfaces ⚠️ [Pending Candidate] warnings)
PYTHONPATH=src python3 -m memory_kernel_kit search "MSRV" --kernel examples/alex-rivera -C 1
```

Create your own fresh Memory Kernel in one command:

```bash
mk init ~/my-memory-kernel --persona "Alex Rivera"
mk doctor --kernel ~/my-memory-kernel
```

---

## CLI Command Reference

All commands work via `mk <subcommand>` (when installed) or `PYTHONPATH=src python3 -m memory_kernel_kit <subcommand>`.

| Command | Purpose | Key Flags & Guards |
| --- | --- | --- |
| `mk init <dir>` | Scaffold a standard Memory Kernel (`AGENTS.md`, `profile.md` with `[user-locked]`, `operating_principles.md`, `environment.md`, `projects/current.md`, `tools/`, `decisions/`, `inbox/`) | `--persona <name>`, `--force` |
| `mk propose` | Stage a new candidate into `inbox/pending/` | `--kernel`, `--title`, `--type`, `--action`, `--target`, `--evidence`, `--summary`, `--body`, `--source`, `--confidence`; enforces **Secret Guard**, **Evidence Anchor Guard**, **Pending Dedup**, and **`[user-locked]` auto-escalation** |
| `mk list` | Display pending or processed candidates | `--kernel`, `--status pending\|processed` |
| `mk search <query>` | Search Markdown slices with lifecycle status awareness | `--kernel`, `--scope all\|projects\|env\|principles`, `--include-dormant`, `--include-history`, `--include-pending`, `-C <lines>`; auto-filters `dormant`/`retired` slices and attaches `⚠️ [Pending Candidate]` notices |
| `mk review` | Audit, approve, or reject pending candidates | `--kernel`, `--audit`, `--approve <id>`, `--reject <id>`, `--force-unlock`; hard-refuses `conflict_hold`/`[user-locked]` without `--force-unlock` |
| `mk sync-pointers` | Generate thin client pointer files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`) | `--kernel`, `--out-dir`, `--clients claude,codex,gemini,cursor`, `--max-bytes 8192`, `--dry-run` |
| `mk doctor` | Whole-kernel health diagnostics | `--kernel`, `--max-entry-bytes 8192`; checks core files, byte budget, relative Markdown links, whole-repo secret scan, and stalled `conflict_hold` items |
| `mk backup` | Verified offline-capable Git bundle backup | `--kernel`, `--dest`, `--state-dir`, `--keep-days 14`, `--keep-newest 3`; `flock` + `git fsck --full` + atomic `.partial` bundle + `git bundle verify` + SHA-256 + monthly snapshot retention + honest 3-stage `status.json` |

---

## Cross-Client Thin Pointer Wiring

Keep one canonical Memory Kernel directory (e.g., `~/memory-kernel`) and generate minimal pointer files inside any code workspace:

```bash
mk sync-pointers \
  --kernel ~/memory-kernel \
  --out-dir ~/workspaces/my-service \
  --clients claude,codex,gemini,cursor \
  --max-bytes 8192
```

Generated workspace entry points:

- `CLAUDE.md` → Claude Code
- `AGENTS.md` → Codex CLI / generic AGENTS-aware runners
- `GEMINI.md` → Gemini CLI / Antigravity
- `.cursorrules` → Cursor

Why enforce `--max-bytes 8192`? Keeping the root router and client entry pointers small and stable prevents prefix-cache churn, preserving high implicit prompt-caching hit rates across sessions while still letting agents lazy-load deep slices on demand.

---

## Honest Three-Stage Git Bundle Disaster Recovery

Cloud-sync folder daemons (iCloud, Dropbox, OneDrive, Syncthing) often trick backup scripts into reporting "backup succeeded" simply because a file was written to a local sync folder — even when the daemon is paused, offline, or conflicted.

`mk backup` refuses to lie about observability:

1. **Single-writer lock**: Acquires a non-blocking `fcntl.flock` on `<state_dir>/backup.lock`.
2. **Integrity & atomic bundle**: Runs `git fsck --full`, creates `<name>.bundle.partial` via `git bundle create --all`, runs `git bundle verify`, and atomically renames.
3. **Cryptographic copy check**: Copies to `--dest`, `fsync`s, verifies destination SHA-256 against the staging SHA-256, and writes a standard `<name>.bundle.sha256` sidecar.
4. **Retention + monthly snapshots**: Keeps the newest `--keep-newest` bundles, all bundles within `--keep-days`, and **one monthly snapshot per calendar month (`YYYYMM`)**.
5. **Honest 3-stage `status.json`**:

```json
{
  "git_fsck": "ok",
  "stages": {
    "bundle": "verified",
    "copy": "verified",
    "cloud_sync": "unknown"
  }
}
```

Local bundle creation (`verified`) and local destination copy (`verified`) are cryptographically proven; remote cloud propagation (`unknown`) is intentionally never fabricated.

Restore any verified bundle anywhere with standard Git:

```bash
sha256sum -c my-kernel-20261224-041000Z.bundle.sha256
git clone my-kernel-20261224-041000Z.bundle restored-memory-kernel
```

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## 中文文档

### 为什么多 Agent 时代需要可审计 Markdown 记忆内核，而不是黑盒向量库？

当你同时使用 **Claude Code、Codex CLI、Gemini / Antigravity、Cursor** 以及常驻后台 Agent 时，传统向量记忆库或各家内置 Memory 面板会迅速暴露四个结构性痛点：

1. **跨客户端记忆分裂**：每个工具各自记住一套零散偏好，换一个终端或编辑器就要重新交待约束。
2. **黑盒幻觉污染**：模型在某次对话里猜错的结论被静默写入向量库，之后每次召回都持续放大错误，却无法 `git diff` 溯源。
3. **静默篡改人工红线**：硬性工程底线（如 MSRV、许可证协议、零遥测或生产禁令）容易被自动化流程顺手覆盖。
4. **首屏膨胀击穿 Prompt Cache**：把所有记忆直接塞进全局系统提示词会导致字节暴涨，破坏隐式前缀缓存命中率。

**`memory-kernel-kit`（CLI：`mk`）** 用 **纯 Python 3.9+ 标准库（零第三方运行时依赖）** 提供了一套轻量化、可审计的开源方案：

- **唯一真相源（Git + Markdown SSOT）**：所有长期记忆以人类可读、可 `git blame`、可代码评审的 Markdown 切片沉淀在单一本地仓库；各 AI 客户端仅保留薄路由指针（`CLAUDE.md`、`AGENTS.md`、`GEMINI.md`、`.cursorrules`）。
- **候选区准入与四重门禁（`mk propose`）**：任何自动写入都必须先进入 `inbox/pending/`，强制通过：
  1. **Secret Guard（密钥硬拦截）**：拦截 `Bearer `、`sk-`、`ghp_`、`AIza`、PEM 私钥、`password=`、`api_key=` 等敏感凭据，命中直接拒绝写入并返回非零退出码；
  2. **Evidence Anchor Guard（证据锚点校验）**：拒绝空泛臆断，强制携带可核查锚点（如 `file:line`、`session:<id>`、`cmd:<exit0>` 或用户原话引用）；
  3. **Pending 去重**：基于词元相似度比对 `inbox/pending/` 既有候选，自动拦截刷屏重复提案；
  4. **`[user-locked]` 自动冲突升级**：目标文件包含 `[user-locked]` 保护块且请求 `override`，或标题/摘要/正文命中锁定段落关键词时，自动将 `Action` 强制升级为 **`conflict_hold`** 并输出告警，严禁静默覆盖人工锁。
- **生命周期感知检索（`mk search`）**：解析每个切片前 15 行的 `Status: active | dormant | retired | index | reference`，默认过滤 `dormant` 与 `retired` 陈旧切片；若命中文件存在指向它的待审候选，自动在结果末尾附加 `⚠️ [Pending Candidate]` 提醒。
- **三态冲突裁决与人工晋升（`mk review`）**：`--audit` 一键区分可安全合入项与 `conflict_hold` 项；`--approve` 遇到 `conflict_hold` 或 `[user-locked]` 且未显式传入 `--force-unlock` 时硬拒绝合入（退出码 `2`）；通过校验后写入目标切片并将原候选归档至 `inbox/processed/` 附带晋升时间戳。
- **薄指针同步与字节预算门禁（`mk sync-pointers`）**：一键为 Claude Code / Codex / Gemini / Cursor 生成指向唯一 Kernel 的薄指针，并校验路由与指针文件严格不超过 `--max-bytes`（默认 `8192` 字节），守护高 Prompt Cache 命中率。
- **全仓健康体检（`mk doctor`）**：一次排查核心文件缺失、`AGENTS.md` 字节超限、Markdown 相对链接断链、全仓意外密钥泄漏以及滞留 `conflict_hold` 数量。
- **诚实三段式 Git Bundle 容灾备份（`mk backup`）**：`fcntl.flock` 单写者互斥锁 + `git fsck --full` + 原子 `.partial` 打包 `git bundle create --all` + `git bundle verify` + 目标目录拷贝 SHA-256 双重校验 + `.bundle.sha256` 伴随文件 + 保留最近 N 份/D 天/每月一份月度快照策略 + 诚实输出 `status.json`（`bundle: verified`, `copy: verified`, `cloud_sync: unknown` —— 绝不把本地同步盘文件落盘伪造为云端已上传）。

### 60 秒体验（基于内置虚构示例 `examples/alex-rivera`）

```bash
# 1. 对示例记忆库执行全仓健康体检
PYTHONPATH=src python3 -m memory_kernel_kit doctor --kernel examples/alex-rivera

# 2. 审计 3 条内置待审候选（2 条 SAFE + 1 条命中 [user-locked] 的 CONFLICT_HOLD）
PYTHONPATH=src python3 -m memory_kernel_kit review --kernel examples/alex-rivera --audit

# 3. 检索 MSRV（自动关联并提示待审候选 ⚠️ [Pending Candidate]）
PYTHONPATH=src python3 -m memory_kernel_kit search "MSRV" --kernel examples/alex-rivera -C 1

# 4. 一键初始化你自己的 Memory Kernel 并为多客户端生成薄指针
PYTHONPATH=src python3 -m memory_kernel_kit init /tmp/my-kernel --persona "Your Name"
PYTHONPATH=src python3 -m memory_kernel_kit sync-pointers \
  --kernel /tmp/my-kernel \
  --out-dir /tmp/my-workspace \
  --clients claude,codex,gemini,cursor \
  --dry-run
```

---

## License

MIT License — see [LICENSE](LICENSE).
