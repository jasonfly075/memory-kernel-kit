"""Shared constants for memory-kernel-kit."""

from __future__ import annotations

DEFAULT_MAX_ENTRY_BYTES = 8192
DEFAULT_DEDUP_THRESHOLD = 0.55

CANDIDATE_TYPES = (
    "profile",
    "preference",
    "environment",
    "project",
    "decision",
    "reference",
    "fact",
    "lesson",
    "policy",
)

CANDIDATE_ACTIONS = ("merge", "override", "conflict_hold")

CANDIDATE_SOURCES = (
    "conversation",
    "file",
    "tool-check",
    "user-explicit",
)

CANDIDATE_CONFIDENCES = ("low", "medium", "high")

SLICE_STATUSES = ("active", "dormant", "retired", "index", "reference")

DORMANT_STATUSES = frozenset({"dormant", "retired"})

CORE_KERNEL_FILES = (
    "AGENTS.md",
    "profile.md",
    "operating_principles.md",
    "environment.md",
    "projects/current.md",
    "inbox/template.md",
)

CLIENT_POINTER_MAP = {
    "claude": "CLAUDE.md",
    "codex": "AGENTS.md",
    "gemini": "GEMINI.md",
    "cursor": ".cursorrules",
}
