"""Data models and Markdown candidate parser/serializer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_YAML_FENCE_START_RE = re.compile(r"^```(?:ya?ml)?\s*$", re.IGNORECASE)
_FENCE_END_RE = re.compile(r"^```\s*$")
_KV_RE = re.compile(r"^(?:[-*]\s+)?(?:\*\*)?([A-Za-z][A-Za-z0-9 _-]{1,30})(?:\*\*)?\s*:\s*(.*)$")
_STATUS_HEADER_RE = re.compile(
    r"^(?:[-*]\s+)?(?:\*\*)?Status(?:\*\*)?\s*:\s*(active|dormant|retired|index|reference)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Candidate:
    """Parsed representation of a Markdown memory candidate file."""

    path: Path
    candidate_id: str
    title: str
    candidate_type: str
    source: str
    confidence: str
    action: str
    target: str
    evidence: str
    status: str
    date: str
    summary: str
    proposed_content: str
    raw_text: str
    metadata: Dict[str, str] = field(default_factory=dict)

    @property
    def target_file(self) -> str:
        rel, _ = split_target(self.target)
        return rel

    @property
    def target_section(self) -> str:
        _, section = split_target(self.target)
        return section


def split_target(target: str) -> Tuple[str, str]:
    """Split a target specification like `profile.md#Section` into `(rel_path, section)`."""
    cleaned = target.strip().strip("`")
    if "#" in cleaned:
        rel, section = cleaned.split("#", 1)
        return rel.strip().lstrip("./"), section.strip()
    return cleaned.lstrip("./"), ""


def parse_slice_status(text: str, max_lines: int = 15) -> str:
    """Parse `Status: active|dormant|retired|index|reference` within the first `max_lines` lines."""
    lines = text.splitlines()[:max_lines]
    for line in lines:
        stripped = line.strip()
        match = _STATUS_HEADER_RE.match(stripped)
        if match:
            return match.group(1).lower()
    return "active"


def _extract_date_from_filename(stem: str) -> str:
    match = re.match(r"^(\d{4}-\d{2}-\d{2})\b", stem)
    return match.group(1) if match else "-"


def _extract_section(lines: List[str], heading_names: Tuple[str, ...]) -> str:
    wanted = {name.lower() for name in heading_names}
    in_section = False
    section_level = 0
    collected: List[str] = []
    in_fence = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            if in_section:
                collected.append(line)
            continue
        if not in_fence:
            h_match = _HEADING_RE.match(line)
            if h_match:
                level = len(h_match.group(1))
                heading_text = h_match.group(2).strip().lower()
                if in_section and level <= section_level:
                    break
                if not in_section and heading_text in wanted:
                    in_section = True
                    section_level = level
                    continue
        if in_section:
            collected.append(line)

    return "\n".join(collected).strip()


def parse_candidate_file(path: Path) -> Candidate:
    """Parse a candidate Markdown file supporting fenced YAML, frontmatter, or bare Key: Value."""
    raw_text = path.read_text(encoding="utf-8")
    lines = raw_text.splitlines()

    title = path.stem
    for line in lines:
        if line.startswith("# "):
            raw_title = line[2:].strip()
            if raw_title.lower().startswith("candidate:"):
                raw_title = raw_title[len("candidate:"):].strip()
            title = raw_title or title
            break

    metadata: Dict[str, str] = {}

    # 1. Try YAML frontmatter (--- ... ---)
    idx = 0
    if lines and lines[0].strip() == "---":
        idx = 1
        while idx < len(lines) and lines[idx].strip() != "---":
            m = _KV_RE.match(lines[idx].strip())
            if m:
                metadata[m.group(1).strip().lower()] = m.group(2).strip()
            idx += 1

    # 2. Try first fenced yaml block
    in_yaml_fence = False
    found_yaml_fence = False
    for line in lines:
        stripped = line.strip()
        if not in_yaml_fence and _YAML_FENCE_START_RE.match(stripped):
            in_yaml_fence = True
            found_yaml_fence = True
            continue
        if in_yaml_fence:
            if _FENCE_END_RE.match(stripped):
                break
            m = _KV_RE.match(stripped)
            if m:
                key = m.group(1).strip().lower()
                val = m.group(2).strip()
                metadata.setdefault(key, val)

    # 3. Also scan top-level Key: Value lines before first ## heading if keys missing
    if not found_yaml_fence:
        for line in lines:
            if line.startswith("## "):
                break
            m = _KV_RE.match(line.strip())
            if m:
                key = m.group(1).strip().lower()
                val = m.group(2).strip()
                metadata.setdefault(key, val)

    # 4. Also check Review Decision / Promotion Record sections for processed status
    review_section = _extract_section(lines, ("review decision", "promotion record"))
    if review_section:
        for line in review_section.splitlines():
            m = _KV_RE.match(line.strip())
            if m:
                key = m.group(1).strip().lower()
                if key in {"status", "promoted-at", "reviewed-at"}:
                    metadata[key] = m.group(2).strip()

    summary = _extract_section(lines, ("summary",))
    proposed_content = _extract_section(lines, ("proposed content", "proposed update", "content"))
    if not summary and proposed_content:
        first_non_empty = next(
            (ln.strip() for ln in proposed_content.splitlines() if ln.strip()),
            "",
        )
        summary = first_non_empty

    date_val = metadata.get("date") or metadata.get("created") or _extract_date_from_filename(path.stem)
    if len(date_val) >= 10:
        date_val = date_val[:10]

    return Candidate(
        path=path,
        candidate_id=path.stem,
        title=title,
        candidate_type=metadata.get("type", "unknown").lower(),
        source=metadata.get("source", "unknown"),
        confidence=metadata.get("confidence", "medium").lower(),
        action=metadata.get("action", "merge").lower(),
        target=metadata.get("target", ""),
        evidence=metadata.get("evidence", ""),
        status=metadata.get("status", "pending").lower(),
        date=date_val,
        summary=summary,
        proposed_content=proposed_content or summary,
        raw_text=raw_text,
        metadata=metadata,
    )


def slugify(text: str, max_len: int = 42) -> str:
    """Create an ASCII URL/filename-safe slug from a title."""
    lowered = text.lower()
    ascii_only = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    if not ascii_only:
        ascii_only = "candidate"
    return ascii_only[:max_len].rstrip("-") or "candidate"


def render_candidate_markdown(
    *,
    title: str,
    candidate_type: str,
    source: str,
    confidence: str,
    action: str,
    target: str,
    evidence: str,
    summary: str,
    body: str,
    created_utc: str,
    escalated_from: Optional[str] = None,
    conflict_reasons: Optional[List[str]] = None,
) -> str:
    """Render a candidate Markdown document compatible with `inbox/template.md`."""
    lines = [
        f"# Candidate: {title}",
        "",
        "```yaml",
        f"Type: {candidate_type}",
        f"Source: {source}",
        f"Confidence: {confidence}",
        f"Action: {action}",
        f"Target: {target}",
        f"Evidence: {evidence}",
        f"Created: {created_utc}",
    ]
    if escalated_from:
        lines.append(f"Requested-Action: {escalated_from}")
    lines.extend(["```", ""])

    lines.extend(["## Summary", "", summary.strip(), ""])

    proposed_block = body.strip() if body.strip() else f"- {summary.strip()}"
    lines.extend(["## Proposed Content", "", proposed_block, ""])

    if conflict_reasons:
        lines.extend(
            [
                "## Conflict Explanation & Required Human Decision",
                "",
                "Automated promotion is blocked because this proposal touches a `[user-locked]` boundary:",
                "",
            ]
        )
        for reason in conflict_reasons:
            lines.append(f"- {reason}")
        lines.extend(
            [
                "",
                "Human review is required. Run `mk review --kernel <dir> --reject <id>` to discard, "
                "or `mk review --kernel <dir> --approve <id> --force-unlock` after explicit manual sign-off.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Review Notes",
                "",
                f"- Proposed for `{target}` via `mk propose`.",
                "- Verified against secret guard, evidence anchor guard, and `[user-locked]` boundaries.",
                "",
            ]
        )

    return "\n".join(lines)
