"""Safety guards: Secret Guard, Evidence Anchor Guard, [user-locked] Guard, and Pending Dedup."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from .constants import DEFAULT_DEDUP_THRESHOLD
from .models import Candidate, parse_candidate_file, split_target


@dataclass(frozen=True)
class SecretFinding:
    """Single secret match detected by the Secret Guard."""

    rule: str
    line_no: int
    redacted: str


@dataclass(frozen=True)
class LockedBlock:
    """A `[user-locked]` protected section or line inside a Markdown file."""

    heading: str
    start_line: int
    end_line: int
    content: str
    high_signal_terms: Set[str] = field(default_factory=set)
    general_terms: Set[str] = field(default_factory=set)


@dataclass(frozen=True)
class LockedConflictResult:
    """Result of evaluating whether a candidate conflicts with `[user-locked]` blocks."""

    is_conflict: bool
    reasons: List[str] = field(default_factory=list)
    matched_blocks: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class DuplicateMatch:
    """Result when a proposed candidate duplicates an existing pending candidate."""

    existing_path: Path
    existing_title: str
    similarity: float


_SECRET_PATTERNS: Sequence[Tuple[str, re.Pattern[str]]] = (
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]{6,}=*")),
    ("openai_or_sk_key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{10,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{10,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{16,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("pem_private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "credential_assignment",
        re.compile(
            r"\b(?:password|passwd|api_key|apikey|secret_key|access_token)\s*=\s*['\"]?([^\s'\"`<>]{4,})['\"]?",
            re.IGNORECASE,
        ),
    ),
)

_PLACEHOLDER_SECRET_VALUES = frozenset(
    {
        "placeholder",
        "example",
        "redacted",
        "changeme",
        "your_api_key",
        "your-api-key",
        "your_password",
        "your-password",
        "dummy",
        "none",
        "null",
    }
)

_EVIDENCE_PLACEHOLDERS = frozenset(
    {
        "",
        "-",
        ".",
        "none",
        "n/a",
        "na",
        "null",
        "tbd",
        "todo",
        "unknown",
        "trust me",
        "guess",
        "memory",
    }
)

_EVIDENCE_ANCHOR_PATTERNS: Sequence[re.Pattern[str]] = (
    # file:line or file path with extension
    re.compile(r"(?:^|[\s(`\"'])[\w./-]+\.[A-Za-z0-9]{1,8}(?::\d+(?:-\d+)?)?\b"),
    # path with slash
    re.compile(r"(?:^|[\s(`\"'])(?:\.{0,2}/)?[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+"),
    # session:<id> or session-<id>
    re.compile(r"\bsession[:\-][A-Za-z0-9._-]{2,}\b", re.IGNORECASE),
    # cmd:<...>
    re.compile(r"\bcmd:[^\s;]{2,}", re.IGNORECASE),
    # commit:<hash> / pr:<num> / issue:<num>
    re.compile(r"\b(?:commit|pr|issue|ticket|rfc)[:#][A-Za-z0-9._-]{1,}\b", re.IGNORECASE),
    # URL
    re.compile(r"https?://\S+", re.IGNORECASE),
    # backticked command or symbol
    re.compile(r"`[^`]{2,}`"),
    # quoted user statement or explicit user attribution
    re.compile(r"(?:\"[^\"]{4,}\"|'[^']{4,}'|“[^”]{4,}”|「[^」]{2,}」|\buser(?:-quote|-explicit)?:\s*\S+)", re.IGNORECASE),
    # exit code or test verification anchor
    re.compile(r"\b(?:exit[=\s]*0|verified\s+on\s+\S+|test\s+[A-Za-z0-9_.:-]+)\b", re.IGNORECASE),
)

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "into", "over", "under",
        "must", "never", "always", "should", "shall", "will", "would", "could", "have",
        "has", "had", "not", "are", "was", "were", "been", "being", "any", "all", "can",
        "may", "might", "only", "when", "where", "what", "which", "while", "then", "than",
        "also", "such", "use", "using", "used", "make", "made", "keep", "run", "running",
        "update", "updated", "add", "added", "change", "changed", "rule", "rules", "policy",
        "section", "file", "note", "notes", "hard", "constraints", "constraint", "locked",
        "user-locked", "action", "conflict_hold", "merge", "override", "pending", "inbox",
        "candidate", "propose", "proposed", "review", "human", "manual", "approval",
        "sign-off", "explicit", "do", "does", "did", "without", "requires", "require",
        "auto-modify", "modify", "relax", "touching", "written", "core", "project",
    }
)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_UNBACKTICKED_LOCK_RE = re.compile(r"(?<!`)\[user-locked\](?!`)", re.IGNORECASE)
_BOLD_SPAN_RE = re.compile(r"\*\*([^*]{2,80})\*\*")
_BACKTICK_SPAN_RE = re.compile(r"`([^`]{2,80})`")
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{1,}")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


def _redact(raw: str) -> str:
    stripped = raw.strip()
    if len(stripped) <= 8:
        return stripped[:2] + "***"
    return stripped[:4] + "***" + stripped[-2:]


def scan_secrets(text: str) -> List[SecretFinding]:
    """Scan text for hardcoded secrets, tokens, private keys, or credential assignments."""
    findings: List[SecretFinding] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in _SECRET_PATTERNS:
            for match in pattern.finditer(line):
                matched = match.group(0)
                if rule_name == "credential_assignment":
                    val = match.group(1).strip().lower()
                    if val in _PLACEHOLDER_SECRET_VALUES or set(val) <= {"*", "x", "."}:
                        continue
                findings.append(
                    SecretFinding(
                        rule=rule_name,
                        line_no=line_no,
                        redacted=_redact(matched),
                    )
                )
    return findings


def validate_evidence_anchor(evidence: str) -> Tuple[bool, str]:
    """Ensure `--evidence` carries a non-empty, verifiable anchor."""
    cleaned = evidence.strip()
    if not cleaned or cleaned.lower() in _EVIDENCE_PLACEHOLDERS:
        return (
            False,
            "Evidence cannot be empty or a placeholder. Provide a verifiable anchor such as "
            "`file:line`, `session:<id>`, `cmd:<command/exit0>`, `commit:<hash>`, or a quoted user statement.",
        )
    if len(cleaned) < 4:
        return (
            False,
            "Evidence is too short to be auditable (minimum 4 characters with a concrete anchor).",
        )
    for pattern in _EVIDENCE_ANCHOR_PATTERNS:
        if pattern.search(cleaned):
            return True, ""
    return (
        False,
        "Evidence lacks a recognizable verifiable anchor. Include at least one of: "
        "`file:line` (or file path), `session:<id>`, `cmd:<...>`, `commit:<hash>`, "
        "backticked command/symbol, URL, or quoted user statement (\"...\").",
    )


def tokenize_text(text: str) -> Set[str]:
    """Tokenize English identifiers/words and CJK bigrams for similarity and keyword checks."""
    lowered = text.lower()
    tokens: Set[str] = set()
    for tok in _TOKEN_RE.findall(lowered):
        tok_clean = tok.strip("._-")
        if len(tok_clean) >= 2 and tok_clean not in _STOPWORDS:
            tokens.add(tok_clean)
    for cjk_run in _CJK_RE.findall(lowered):
        if len(cjk_run) == 1:
            tokens.add(cjk_run)
        else:
            for idx in range(len(cjk_run) - 1):
                tokens.add(cjk_run[idx : idx + 2])
    return tokens


def _extract_high_signal_terms(block_text: str) -> Set[str]:
    """Extract high-signal keywords (bold labels, backtick literals, versions, acronyms)."""
    terms: Set[str] = set()
    for span in _BOLD_SPAN_RE.findall(block_text):
        terms.update(tokenize_text(span))
    for span in _BACKTICK_SPAN_RE.findall(block_text):
        terms.update(tokenize_text(span))
    # Also capture uppercase acronyms (e.g. MSRV, GPL, AGPL, TLS, WAL) and version numbers
    for acronym in re.findall(r"\b[A-Z][A-Z0-9_-]{2,}\b", block_text):
        low = acronym.lower()
        if low not in _STOPWORDS and low != "locked":
            terms.add(low)
    for ver in re.findall(r"\b\d+\.\d+(?:\.\d+)?\b", block_text):
        terms.add(ver)
    return terms


def extract_locked_blocks(text: str) -> List[LockedBlock]:
    """Extract all `[user-locked]` sections and unbackticked locked lines from Markdown text."""
    lines = text.splitlines()
    blocks: List[LockedBlock] = []
    in_fence = False
    idx = 0

    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            idx += 1
            continue
        if in_fence:
            idx += 1
            continue

        h_match = _HEADING_RE.match(line)
        if h_match and _UNBACKTICKED_LOCK_RE.search(h_match.group(2)):
            level = len(h_match.group(1))
            heading = h_match.group(2).strip()
            start = idx + 1
            body_lines = [line]
            idx += 1
            inner_fence = False
            while idx < len(lines):
                cur = lines[idx]
                if cur.strip().startswith("```"):
                    inner_fence = not inner_fence
                    body_lines.append(cur)
                    idx += 1
                    continue
                if not inner_fence:
                    next_h = _HEADING_RE.match(cur)
                    if next_h and len(next_h.group(1)) <= level:
                        break
                body_lines.append(cur)
                idx += 1
            content = "\n".join(body_lines)
            blocks.append(
                LockedBlock(
                    heading=heading,
                    start_line=start,
                    end_line=idx,
                    content=content,
                    high_signal_terms=_extract_high_signal_terms(content),
                    general_terms=tokenize_text(content),
                )
            )
            continue

        if _UNBACKTICKED_LOCK_RE.search(line):
            blocks.append(
                LockedBlock(
                    heading=stripped[:80],
                    start_line=idx + 1,
                    end_line=idx + 1,
                    content=line,
                    high_signal_terms=_extract_high_signal_terms(line),
                    general_terms=tokenize_text(line),
                )
            )
        idx += 1

    return blocks


def _normalize_heading(text: str) -> str:
    cleaned = re.sub(r"\[user-locked\]", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", cleaned.lower()).strip()
    return cleaned


def check_locked_conflict(
    kernel_dir: Path,
    target: str,
    action: str,
    title: str,
    summary: str,
    body: str,
) -> LockedConflictResult:
    """Detect whether a proposal touches or conflicts with any `[user-locked]` block."""
    rel_path, section = split_target(target)
    reasons: List[str] = []
    matched_blocks: List[str] = []

    if section and re.search(r"\[user-locked\]", section, re.IGNORECASE):
        reasons.append(f"Target section `{section}` explicitly points to a `[user-locked]` heading.")
        matched_blocks.append(section)

    target_path = (kernel_dir / rel_path).resolve()
    try:
        target_path.relative_to(kernel_dir.resolve())
    except ValueError:
        return LockedConflictResult(
            is_conflict=bool(reasons),
            reasons=reasons,
            matched_blocks=matched_blocks,
        )

    if not target_path.is_file():
        return LockedConflictResult(
            is_conflict=bool(reasons),
            reasons=reasons,
            matched_blocks=matched_blocks,
        )

    text = target_path.read_text(encoding="utf-8")
    locked_blocks = extract_locked_blocks(text)
    if not locked_blocks:
        return LockedConflictResult(
            is_conflict=bool(reasons),
            reasons=reasons,
            matched_blocks=matched_blocks,
        )

    norm_section = _normalize_heading(section) if section else ""
    proposal_text = f"{title}\n{summary}\n{body}"
    proposal_tokens = tokenize_text(proposal_text)

    if action.lower() == "override":
        block_names = ", ".join(b.heading for b in locked_blocks)
        reasons.append(
            f"Target file `{rel_path}` contains `[user-locked]` block(s) ({block_names}) "
            "and requested action is `override`; silent override is prohibited."
        )
        matched_blocks.extend(b.heading for b in locked_blocks)

    for block in locked_blocks:
        norm_block_heading = _normalize_heading(block.heading)
        if norm_section and norm_section == norm_block_heading:
            msg = f"Target section `{section}` matches `[user-locked]` section `{block.heading}` (L{block.start_line}-L{block.end_line})."
            if msg not in reasons:
                reasons.append(msg)
            if block.heading not in matched_blocks:
                matched_blocks.append(block.heading)
            continue

        high_overlap = sorted(proposal_tokens & block.high_signal_terms)
        general_overlap = sorted(proposal_tokens & block.general_terms)
        if high_overlap:
            reasons.append(
                f"Proposal content overlaps protected `[user-locked]` section `{block.heading}` "
                f"on key term(s): {', '.join(high_overlap[:6])}."
            )
            if block.heading not in matched_blocks:
                matched_blocks.append(block.heading)
        elif len(general_overlap) >= 2:
            reasons.append(
                f"Proposal content overlaps protected `[user-locked]` section `{block.heading}` "
                f"on term(s): {', '.join(general_overlap[:6])}."
            )
            if block.heading not in matched_blocks:
                matched_blocks.append(block.heading)

    return LockedConflictResult(
        is_conflict=bool(reasons),
        reasons=reasons,
        matched_blocks=matched_blocks,
    )


def jaccard_similarity(left: Set[str], right: Set[str]) -> float:
    """Compute Jaccard similarity between two token sets."""
    if not left or not right:
        return 0.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def find_duplicate_pending(
    pending_dir: Path,
    target: str,
    title: str,
    summary: str,
    body: str,
    threshold: float = DEFAULT_DEDUP_THRESHOLD,
) -> Optional[DuplicateMatch]:
    """Check `inbox/pending/*.md` for high-similarity duplicate candidates."""
    if not pending_dir.is_dir():
        return None

    new_target_file, _ = split_target(target)
    new_norm_title = re.sub(r"\s+", " ", title.strip().lower())
    new_tokens = tokenize_text(f"{title}\n{summary}\n{body}")

    best_match: Optional[DuplicateMatch] = None
    best_score = 0.0

    for md_path in sorted(pending_dir.glob("*.md")):
        existing: Candidate = parse_candidate_file(md_path)
        existing_norm_title = re.sub(r"\s+", " ", existing.title.strip().lower())
        if new_norm_title and new_norm_title == existing_norm_title:
            return DuplicateMatch(
                existing_path=md_path,
                existing_title=existing.title,
                similarity=1.0,
            )

        existing_tokens = tokenize_text(
            f"{existing.title}\n{existing.summary}\n{existing.proposed_content}"
        )
        jaccard = jaccard_similarity(new_tokens, existing_tokens)

        overlap_coeff = 0.0
        shared_count = len(new_tokens & existing_tokens)
        min_len = min(len(new_tokens), len(existing_tokens))
        if min_len > 0:
            overlap_coeff = shared_count / min_len

        same_target = existing.target_file == new_target_file and bool(new_target_file)
        is_dup = jaccard >= threshold or (same_target and overlap_coeff >= 0.72 and shared_count >= 4)
        score = max(jaccard, overlap_coeff if (same_target and shared_count >= 4) else 0.0)
        if is_dup and score > best_score:
            best_score = score
            best_match = DuplicateMatch(
                existing_path=md_path,
                existing_title=existing.title,
                similarity=round(score, 3),
            )

    return best_match


def iter_markdown_files(root: Path) -> Iterable[Path]:
    """Yield Markdown files under `root`, excluding `.git` directories."""
    for path in sorted(root.rglob("*.md")):
        if ".git" in path.parts:
            continue
        yield path
