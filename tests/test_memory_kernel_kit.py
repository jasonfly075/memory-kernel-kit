"""Comprehensive stdlib unittest suite for memory-kernel-kit."""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import List, Tuple

from memory_kernel_kit.cli import main


REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_KERNEL = REPO_ROOT / "examples" / "alex-rivera"


def run_cli(argv: List[str]) -> Tuple[int, str, str]:
    """Invoke `mk` CLI in-process and capture `(exit_code, stdout, stderr)`."""
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        try:
            code = main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out_buf.getvalue(), err_buf.getvalue()


class MemoryKernelKitTestCase(unittest.TestCase):
    """End-to-end and guard unit tests for all `mk` subcommands."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="mk-test-")
        self.tmp_path = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _init_kernel(self, name: str = "kernel", persona: str = "Jordan Lee") -> Path:
        kernel_dir = self.tmp_path / name
        code, out, err = run_cli(["init", str(kernel_dir), "--persona", persona])
        self.assertEqual(code, 0, msg=f"init failed: {out}\n{err}")
        return kernel_dir

    # 1. init + doctor baseline + overwrite protection
    def test_01_init_creates_skeleton_and_passes_doctor(self) -> None:
        kernel = self._init_kernel("fresh-kernel", persona="Sam Chen")

        for rel in (
            "AGENTS.md",
            "profile.md",
            "operating_principles.md",
            "environment.md",
            "projects/current.md",
            "tools/README.md",
            "decisions/README.md",
            "inbox/template.md",
        ):
            self.assertTrue((kernel / rel).is_file(), f"missing {rel}")

        self.assertTrue((kernel / "inbox/pending").is_dir())
        self.assertTrue((kernel / "inbox/processed").is_dir())
        self.assertIn("[user-locked]", (kernel / "profile.md").read_text(encoding="utf-8"))

        # Re-init without --force must fail
        code, out, _ = run_cli(["init", str(kernel)])
        self.assertNotEqual(code, 0)
        self.assertIn("--force", out)

        # Re-init with --force succeeds
        code, _, _ = run_cli(["init", str(kernel), "--persona", "Sam Chen", "--force"])
        self.assertEqual(code, 0)

        # Doctor passes cleanly on freshly initialized kernel
        code, out, err = run_cli(["doctor", "--kernel", str(kernel)])
        self.assertEqual(code, 0, msg=f"doctor failed: {out}\n{err}")
        self.assertIn("Overall: HEALTHY", out)

    # 2. Secret Guard blocks sensitive patterns
    def test_02_propose_secret_guard_blocks_tokens_and_keys(self) -> None:
        kernel = self._init_kernel()
        secret_samples = [
            "Bearer " + "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.synthetic",
            "".join(("sk", "-1234567890abcdef123456")),
            "".join(("ghp", "_1234567890abcdefghij")),
            "".join(("AIza", "SyDummyExampleKey1234567890")),
            "".join(("-----BEGIN ", "RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA")),
            "pass" + "word=Sup3rS3cretValue!",
            "api_" + "key=tok_live_9876543210",
        ]
        for idx, secret in enumerate(secret_samples):
            code, _, err = run_cli(
                [
                    "propose",
                    "--kernel",
                    str(kernel),
                    "--title",
                    f"Config note {idx}",
                    "--type",
                    "environment",
                    "--action",
                    "merge",
                    "--target",
                    "environment.md",
                    "--evidence",
                    "session:2026-12-24",
                    "--summary",
                    f"Store value {secret}",
                ]
            )
            self.assertNotEqual(code, 0, f"Secret should have been blocked: {secret}")
            self.assertIn("Secret Guard", err)

        self.assertEqual(list((kernel / "inbox/pending").glob("*.md")), [])

    # 3. Evidence Anchor Guard rejects empty/vague evidence
    def test_03_propose_evidence_anchor_guard(self) -> None:
        kernel = self._init_kernel()

        for bad_evidence in ("", "none", "N/A", "trust me", "just noticed it yesterday"):
            code, _, err = run_cli(
                [
                    "propose",
                    "--kernel",
                    str(kernel),
                    "--title",
                    "Use strict linting",
                    "--type",
                    "preference",
                    "--action",
                    "merge",
                    "--target",
                    "operating_principles.md",
                    "--evidence",
                    bad_evidence,
                    "--summary",
                    "Always run linter before commit.",
                ]
            )
            self.assertNotEqual(code, 0, f"Evidence should be rejected: {bad_evidence!r}")
            self.assertIn("Evidence Anchor Guard", err)

        # Valid evidence anchor succeeds
        code, out, err = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Use strict linting",
                "--type",
                "preference",
                "--action",
                "merge",
                "--target",
                "operating_principles.md",
                "--evidence",
                "cmd:ruff check . (exit 0) in ci.yml:24",
                "--summary",
                "Always run linter before commit.",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        self.assertEqual(len(list((kernel / "inbox/pending").glob("*.md"))), 1)

    # 4. [user-locked] auto-escalates override AND keyword overlap to conflict_hold
    def test_04_propose_user_locked_auto_escalates_to_conflict_hold(self) -> None:
        kernel = self._init_kernel()

        # Case A: override targeting file containing [user-locked]
        code, out, err = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Relax profile preferences",
                "--type",
                "profile",
                "--action",
                "override",
                "--target",
                "profile.md",
                "--evidence",
                "session:2026-12-24",
                "--summary",
                "Replace working style preferences in profile.",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        self.assertIn("WARNING: [user-locked] conflict detected", out)
        self.assertIn("Action: conflict_hold", out)

        pending_files = sorted((kernel / "inbox/pending").glob("*.md"))
        self.assertEqual(len(pending_files), 1)
        text_a = pending_files[0].read_text(encoding="utf-8")
        self.assertIn("Action: conflict_hold", text_a)
        self.assertIn("Requested-Action: override", text_a)

        # Case B: merge touching locked keyword (`MIT OR Apache-2.0` / License Baseline)
        code, out, err = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Allow GPL-3.0 core dependency",
                "--type",
                "decision",
                "--action",
                "merge",
                "--target",
                "profile.md#Working Preferences",
                "--evidence",
                "pr:42",
                "--summary",
                "Adjust License Baseline to permit GPL dependencies alongside MIT OR Apache-2.0.",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        self.assertIn("Action: conflict_hold", out)
        self.assertIn("WARNING: [user-locked] conflict detected", out)

    # 5. Pending deduplication blocks near-duplicate proposals
    def test_05_propose_dedup_blocks_duplicate_pending(self) -> None:
        kernel = self._init_kernel()

        code1, out1, err1 = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Pin cargo nextest runner flags",
                "--type",
                "environment",
                "--action",
                "merge",
                "--target",
                "environment.md#Toolchain Defaults",
                "--evidence",
                "cmd:cargo nextest run --no-fail-fast (exit 0)",
                "--summary",
                "Run cargo nextest with --no-fail-fast to collect all workspace test failures.",
            ]
        )
        self.assertEqual(code1, 0, msg=f"{out1}\n{err1}")

        # Near-duplicate proposal targeting same file with overlapping tokens
        code2, _, err2 = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Use cargo nextest --no-fail-fast flag",
                "--type",
                "environment",
                "--action",
                "merge",
                "--target",
                "environment.md#Toolchain Defaults",
                "--evidence",
                "session:2026-12-24",
                "--summary",
                "Run cargo nextest with --no-fail-fast to collect workspace test failures.",
            ]
        )
        self.assertEqual(code2, 3)
        self.assertIn("Duplicate pending candidate", err2)
        self.assertEqual(len(list((kernel / "inbox/pending").glob("*.md"))), 1)

    # 6. list pending and processed
    def test_06_list_pending_and_processed(self) -> None:
        kernel = self._init_kernel()
        code, _, _ = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Document local pytest flag",
                "--type",
                "environment",
                "--action",
                "merge",
                "--target",
                "environment.md#Toolchain Defaults",
                "--evidence",
                "cmd:pytest -q (exit 0)",
                "--summary",
                "Prefer `pytest -q` for quick local iteration.",
            ]
        )
        self.assertEqual(code, 0)

        code, out, _ = run_cli(["list", "--kernel", str(kernel), "--status", "pending"])
        self.assertEqual(code, 0)
        self.assertIn("Document local pytest flag", out)
        self.assertIn("Total pending candidates: 1", out)

        cand_id = next((kernel / "inbox/pending").glob("*.md")).stem
        code, _, _ = run_cli(["review", "--kernel", str(kernel), "--reject", cand_id])
        self.assertEqual(code, 0)

        code, out, _ = run_cli(["list", "--kernel", str(kernel), "--status", "processed"])
        self.assertEqual(code, 0)
        self.assertIn("rejected", out)
        self.assertIn("Total processed candidates: 1", out)

    # 7. search filters dormant/retired by default and surfaces pending candidate notice
    def test_07_search_status_filtering_and_pending_warning(self) -> None:
        kernel = self._init_kernel()

        # Add a dormant slice and a retired slice
        (kernel / "projects" / "legacy-v1.md").write_text(
            "Status: dormant\nUpdated: 2025-01-10\n\n# Legacy v1\n\nQuantumWidget protocol notes.\n",
            encoding="utf-8",
        )
        (kernel / "projects" / "deprecated-v0.md").write_text(
            "Status: retired\nUpdated: 2024-06-01\n\n# Deprecated v0\n\nQuantumWidget archive.\n",
            encoding="utf-8",
        )
        (kernel / "projects" / "active-v2.md").write_text(
            "Status: active\nUpdated: 2026-12-24\n\n# Active v2\n\nQuantumWidget active runtime.\n",
            encoding="utf-8",
        )

        # Add a pending candidate pointing to active-v2.md
        code, _, _ = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Tune QuantumWidget buffer size",
                "--type",
                "project",
                "--action",
                "merge",
                "--target",
                "projects/active-v2.md",
                "--evidence",
                "bench/run.py:88",
                "--summary",
                "Increase ring buffer to 64 KiB for QuantumWidget.",
            ]
        )
        self.assertEqual(code, 0)

        # Default search excludes dormant & retired, includes active + pending warning
        code, out, _ = run_cli(["search", "QuantumWidget", "--kernel", str(kernel), "-C", "1"])
        self.assertEqual(code, 0)
        self.assertIn("projects/active-v2.md", out)
        self.assertNotIn("projects/legacy-v1.md", out)
        self.assertNotIn("projects/deprecated-v0.md", out)
        self.assertIn("⚠️ [Pending Candidate]", out)
        self.assertIn("2 dormant/retired slice(s) filtered out", out)

        # With --include-dormant, legacy-v1 and deprecated-v0 appear
        code, out, _ = run_cli(
            ["search", "QuantumWidget", "--kernel", str(kernel), "--include-dormant"]
        )
        self.assertEqual(code, 0)
        self.assertIn("projects/legacy-v1.md", out)
        self.assertIn("projects/deprecated-v0.md", out)

    # 8. search scope filtering
    def test_08_search_scopes(self) -> None:
        kernel = self._init_kernel()
        (kernel / "environment.md").write_text(
            (kernel / "environment.md").read_text(encoding="utf-8") + "\nSharedMarkerToken env\n",
            encoding="utf-8",
        )
        (kernel / "projects" / "current.md").write_text(
            (kernel / "projects" / "current.md").read_text(encoding="utf-8") + "\nSharedMarkerToken proj\n",
            encoding="utf-8",
        )

        code, out_env, _ = run_cli(
            ["search", "SharedMarkerToken", "--kernel", str(kernel), "--scope", "env"]
        )
        self.assertEqual(code, 0)
        self.assertIn("environment.md", out_env)
        self.assertNotIn("projects/current.md", out_env)

        code, out_proj, _ = run_cli(
            ["search", "SharedMarkerToken", "--kernel", str(kernel), "--scope", "projects"]
        )
        self.assertEqual(code, 0)
        self.assertIn("projects/current.md", out_proj)
        self.assertNotIn("environment.md", out_proj)

    # 9. review blocks conflict_hold without --force-unlock, allows with --force-unlock
    def test_09_review_blocks_locked_without_force_unlock(self) -> None:
        kernel = self._init_kernel()

        code, _, _ = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Modify license policy",
                "--type",
                "profile",
                "--action",
                "override",
                "--target",
                "profile.md#[user-locked] Hard Engineering Constraints",
                "--evidence",
                "User explicitly asked: \"review dual license constraint\"",
                "--summary",
                "Re-evaluate License Baseline rule.",
                "--body",
                "- **License Exception**: Approved after legal sign-off.",
            ]
        )
        self.assertEqual(code, 0)
        cand_id = next((kernel / "inbox/pending").glob("*.md")).stem

        # Audit flags it as CONFLICT_HOLD
        code, audit_out, _ = run_cli(["review", "--kernel", str(kernel), "--audit"])
        self.assertEqual(code, 0)
        self.assertIn("CONFLICT_HOLD", audit_out)

        # Approve without --force-unlock MUST fail with non-zero exit code
        code, _, err = run_cli(["review", "--kernel", str(kernel), "--approve", cand_id])
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", err)
        self.assertTrue((kernel / "inbox/pending" / f"{cand_id}.md").is_file())

        # Approve WITH --force-unlock succeeds and moves to inbox/processed/
        code, out, err = run_cli(
            ["review", "--kernel", str(kernel), "--approve", cand_id, "--force-unlock"]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        self.assertFalse((kernel / "inbox/pending" / f"{cand_id}.md").exists())
        processed_file = kernel / "inbox/processed" / f"{cand_id}.md"
        self.assertTrue(processed_file.is_file())
        self.assertIn("Force-Unlock: true", processed_file.read_text(encoding="utf-8"))
        self.assertIn("License Exception", (kernel / "profile.md").read_text(encoding="utf-8"))

    # 10. review approves safe candidate and inserts under target heading
    def test_10_review_approve_safe_candidate_inserts_into_section(self) -> None:
        kernel = self._init_kernel()
        code, _, _ = run_cli(
            [
                "propose",
                "--kernel",
                str(kernel),
                "--title",
                "Add deterministic benchmark note",
                "--type",
                "preference",
                "--action",
                "merge",
                "--target",
                "operating_principles.md#Communication & Reasoning",
                "--evidence",
                "session:2026-12-24",
                "--summary",
                "Always report p50 and p99 latencies when comparing implementations.",
                "--body",
                "- **Latency percentiles**: Always report p50, p95, and p99 alongside throughput.",
            ]
        )
        self.assertEqual(code, 0)
        cand_id = next((kernel / "inbox/pending").glob("*.md")).stem

        code, out, err = run_cli(["review", "--kernel", str(kernel), "--approve", cand_id])
        self.assertEqual(code, 0, msg=f"{out}\n{err}")

        updated = (kernel / "operating_principles.md").read_text(encoding="utf-8")
        self.assertIn("Latency percentiles", updated)
        self.assertIn(f"<!-- promoted: {cand_id}", updated)
        # Ensure it was inserted before `## Memory Governance`
        self.assertLess(updated.index("Latency percentiles"), updated.index("## Memory Governance"))
        self.assertTrue((kernel / "inbox/processed" / f"{cand_id}.md").is_file())

    # 11. sync-pointers generates client files, supports --dry-run, enforces byte budget
    def test_11_sync_pointers_and_byte_budget_gate(self) -> None:
        kernel = self._init_kernel()
        workspace = self.tmp_path / "workspace"

        # Dry run writes nothing
        code, out, err = run_cli(
            [
                "sync-pointers",
                "--kernel",
                str(kernel),
                "--out-dir",
                str(workspace),
                "--clients",
                "claude,codex,gemini,cursor",
                "--dry-run",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        self.assertIn("DRY-RUN", out)
        self.assertFalse(workspace.exists())

        # Tight byte budget fails with exit code 2
        code, _, err = run_cli(
            [
                "sync-pointers",
                "--kernel",
                str(kernel),
                "--out-dir",
                str(workspace),
                "--max-bytes",
                "64",
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("byte budget gate failed", err)
        self.assertFalse(workspace.exists())

        # Normal run writes all 4 thin pointers
        code, out, err = run_cli(
            [
                "sync-pointers",
                "--kernel",
                str(kernel),
                "--out-dir",
                str(workspace),
                "--clients",
                "claude,codex,gemini,cursor",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        for filename in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules"):
            pointer = workspace / filename
            self.assertTrue(pointer.is_file(), f"missing {filename}")
            text = pointer.read_text(encoding="utf-8")
            self.assertIn(str(kernel.resolve()), text)
            self.assertLessEqual(len(text.encode("utf-8")), 8192)

    # 12. doctor detects broken links, secret leaks, and oversized AGENTS.md
    def test_12_doctor_detects_broken_links_secrets_and_budget_overflow(self) -> None:
        kernel = self._init_kernel()

        # Inject a broken relative link
        (kernel / "projects" / "current.md").write_text(
            "Status: active\n\n# Current\n\nSee [missing doc](does-not-exist.md).\n",
            encoding="utf-8",
        )
        # Inject a synthetic secret assembled at runtime to avoid static scanner false positives
        fake_tok = "".join(("ghp", "_1234567890abcdefghij"))
        (kernel / "environment.md").write_text(
            f"Status: active\n\n# Env\n\nToken: {fake_tok}\n",
            encoding="utf-8",
        )

        code, out, _ = run_cli(["doctor", "--kernel", str(kernel), "--max-entry-bytes", "100"])
        self.assertEqual(code, 1)
        self.assertIn("Router Byte Budget", out)
        self.assertIn("Relative Links", out)
        self.assertIn("does-not-exist.md", out)
        self.assertIn("Secret Guard Scan", out)
        self.assertIn("UNHEALTHY", out)

    # 13. backup creates verified git bundle, honest 3-stage status.json, and round-trips via git clone
    def test_13_backup_bundle_verify_roundtrip_and_pruning(self) -> None:
        kernel = self._init_kernel("git-kernel", persona="Taylor Morgan")
        backup_dest = self.tmp_path / "backups"
        state_dir = self.tmp_path / "backup-state"

        # Initialize a real Git repo and commit the kernel
        for cmd in (
            ["git", "-C", str(kernel), "init"],
            ["git", "-C", str(kernel), "config", "user.email", "taylor@example.invalid"],
            ["git", "-C", str(kernel), "config", "user.name", "Taylor Morgan"],
            ["git", "-C", str(kernel), "add", "-A"],
            ["git", "-C", str(kernel), "commit", "-m", "init: bootstrap kernel"],
        ):
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, msg=f"{cmd} failed: {res.stderr}")

        # Seed synthetic older bundles from past months to verify retention + monthly snapshot policy
        backup_dest.mkdir(parents=True, exist_ok=True)
        for old_name in (
            "git-kernel-20250105-000000Z.bundle",
            "git-kernel-20250120-000000Z.bundle",
            "git-kernel-20250210-000000Z.bundle",
        ):
            (backup_dest / old_name).write_bytes(b"synthetic-old-bundle")
            (backup_dest / f"{old_name}.sha256").write_text("00  " + old_name + "\n", encoding="utf-8")

        code, out, err = run_cli(
            [
                "backup",
                "--kernel",
                str(kernel),
                "--dest",
                str(backup_dest),
                "--state-dir",
                str(state_dir),
                "--keep-days",
                "14",
                "--keep-newest",
                "1",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")

        # Verify honest 3-stage status.json
        status_path = state_dir / "status.json"
        self.assertTrue(status_path.is_file())
        status = json.loads(status_path.read_text(encoding="utf-8"))
        self.assertEqual(status["git_fsck"], "ok")
        self.assertEqual(status["stages"]["bundle"], "verified")
        self.assertEqual(status["stages"]["copy"], "verified")
        self.assertEqual(status["stages"]["cloud_sync"], "unknown")

        # Verify SHA-256 sidecar matches actual bundle bytes
        bundle_path = Path(status["bundle_path"])
        sidecar_path = Path(status["sha256_file"])
        self.assertTrue(bundle_path.is_file())
        self.assertTrue(sidecar_path.is_file())
        actual_sha = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
        self.assertEqual(actual_sha, status["sha256"])
        self.assertIn(actual_sha, sidecar_path.read_text(encoding="utf-8"))

        # Verify monthly snapshot retention pruned 20250105 while keeping 20250120 and 20250210
        self.assertIn("git-kernel-20250105-000000Z.bundle", status["pruned_bundles"])
        self.assertFalse((backup_dest / "git-kernel-20250105-000000Z.bundle").exists())
        self.assertTrue((backup_dest / "git-kernel-20250120-000000Z.bundle").is_file())
        self.assertTrue((backup_dest / "git-kernel-20250210-000000Z.bundle").is_file())

        # Round-trip restore verification: `git bundle verify` + `git clone <bundle>`
        verify_res = subprocess.run(
            ["git", "-C", str(kernel), "bundle", "verify", str(bundle_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(verify_res.returncode, 0, msg=verify_res.stderr)

        restored_dir = self.tmp_path / "restored-kernel"
        clone_res = subprocess.run(
            ["git", "clone", str(bundle_path), str(restored_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(clone_res.returncode, 0, msg=clone_res.stderr)
        self.assertEqual(
            (restored_dir / "profile.md").read_text(encoding="utf-8"),
            (kernel / "profile.md").read_text(encoding="utf-8"),
        )

    # 14. backup flock prevents concurrent writers
    def test_14_backup_flock_blocks_concurrent_writer(self) -> None:
        kernel = self._init_kernel("locked-git")
        backup_dest = self.tmp_path / "backups-locked"
        state_dir = self.tmp_path / "state-locked"
        state_dir.mkdir(parents=True, exist_ok=True)
        lock_file = state_dir / "backup.lock"

        with lock_file.open("a+", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                code, _, err = run_cli(
                    [
                        "backup",
                        "--kernel",
                        str(kernel),
                        "--dest",
                        str(backup_dest),
                        "--state-dir",
                        str(state_dir),
                    ]
                )
                self.assertEqual(code, 4)
                self.assertIn("holds lock", err)
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    # 15. End-to-end validation against bundled examples/alex-rivera fixture
    def test_15_examples_alex_rivera_read_only_and_copied_promotion_flow(self) -> None:
        self.assertTrue(EXAMPLE_KERNEL.is_dir(), "examples/alex-rivera fixture missing")

        # Read-only checks directly on examples/alex-rivera
        code, doc_out, doc_err = run_cli(["doctor", "--kernel", str(EXAMPLE_KERNEL)])
        self.assertEqual(code, 0, msg=f"{doc_out}\n{doc_err}")
        self.assertIn("Overall: HEALTHY", doc_out)
        self.assertIn("0 broken relative links", doc_out)
        self.assertIn("0 secrets detected", doc_out)

        code, audit_out, audit_err = run_cli(["review", "--kernel", str(EXAMPLE_KERNEL), "--audit"])
        self.assertEqual(code, 0, msg=f"{audit_out}\n{audit_err}")
        self.assertIn("safe=2, conflict_hold=1, blocked_secret=0", audit_out)

        code, search_out, _ = run_cli(["search", "MSRV", "--kernel", str(EXAMPLE_KERNEL)])
        self.assertEqual(code, 0)
        self.assertIn("profile.md", search_out)
        self.assertIn("⚠️ [Pending Candidate] 2026-12-22-conflict-hold-msrv-policy.md", search_out)

        # Copy examples/alex-rivera to temp dir to verify live review behavior without mutating repo
        copied = self.tmp_path / "alex-copy"
        shutil.copytree(EXAMPLE_KERNEL, copied)

        # Conflict hold candidate must be refused without --force-unlock
        code, _, err = run_cli(
            [
                "review",
                "--kernel",
                str(copied),
                "--approve",
                "2026-12-22-conflict-hold-msrv-policy",
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", err)

        # Safe merge candidate promotes cleanly into operating_principles.md
        code, out, err = run_cli(
            [
                "review",
                "--kernel",
                str(copied),
                "--approve",
                "2026-12-20-merge-tokio-cancel-safety",
            ]
        )
        self.assertEqual(code, 0, msg=f"{out}\n{err}")
        self.assertIn(
            "Pin non-cancel-safe futures outside `select!` loops",
            (copied / "operating_principles.md").read_text(encoding="utf-8"),
        )
        self.assertTrue(
            (copied / "inbox/processed/2026-12-20-merge-tokio-cancel-safety.md").is_file()
        )


if __name__ == "__main__":
    unittest.main()
