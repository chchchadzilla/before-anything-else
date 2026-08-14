"""Skill / plugin catalog + lexical matcher.

Stdlib only. Fast enough to run inside pre_llm_call without an LLM call.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = {
    "a", "an", "the", "and", "or", "to", "of", "for", "in", "on", "at", "by",
    "is", "it", "as", "be", "do", "if", "my", "me", "we", "you", "your",
    "this", "that", "with", "from", "into", "about", "just", "can", "will",
    "please", "hey", "hi", "yo", "ok", "okay", "yeah", "yes", "no", "not",
    "what", "whats", "when", "where", "how", "why", "who", "i", "im", "ive",
    "use", "using", "used", "make", "made", "get", "got", "also", "some",
}

TASK_VERBS = {
    "build", "fix", "implement", "deploy", "review", "write", "create",
    "scrape", "debug", "test", "publish", "install", "configure", "migrate",
    "design", "analyze", "extract", "generate", "train", "ingest", "refactor",
    "ship", "release", "audit", "triage", "clone", "commit", "merge",
    "schedule", "monitor", "search", "fetch", "parse", "ocr", "rag",
    "email", "calendar", "sheet", "pdf", "pptx", "xlsx", "github", "pr",
}

GREETING_MAX_CHARS = 80
GREETING_MAX_TOKENS = 12

DEFAULT_MAX_SKILLS = 5
DEFAULT_MIN_SCORE = 2.5


@dataclass(frozen=True)
class CatalogItem:
    kind: str  # "skill" | "plugin"
    name: str
    description: str
    tags: Tuple[str, ...] = ()
    path: str = ""
    source: str = ""

    @property
    def haystack(self) -> str:
        return " ".join(
            part for part in (self.name.replace("-", " "), self.description, " ".join(self.tags))
            if part
        )


@dataclass
class Match:
    item: CatalogItem
    score: float
    reasons: List[str] = field(default_factory=list)


@dataclass
class RoutingDecision:
    matches: List[Match]
    gap: bool
    gap_reason: str = ""
    skipped: str = ""
    catalog_size: int = 0

    @property
    def skill_names(self) -> List[str]:
        return [m.item.name for m in self.matches if m.item.kind == "skill"]


def tokenize(text: str) -> List[str]:
    return [t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS and len(t) > 1]


def parse_simple_yaml_map(block: str) -> dict:
    """Tiny frontmatter reader. Handles scalars and [a, b] lists. No nested maps."""
    data: dict = {}
    current_key: Optional[str] = None
    list_acc: Optional[list] = None
    for raw in (block or "").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        if list_acc is not None and re.match(r"^\s+-\s+", line):
            list_acc.append(_unquote(re.sub(r"^\s+-\s+", "", line).strip()))
            continue
        if list_acc is not None:
            data[current_key] = list_acc
            list_acc = None
        m = re.match(r"^([A-Za-z0-9_]+):\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        current_key = key
        if val == "" or val == "|" or val == ">":
            list_acc = []
            continue
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            data[key] = [_unquote(x.strip()) for x in inner.split(",") if x.strip()] if inner else []
            continue
        data[key] = _unquote(val)
    if list_acc is not None and current_key:
        data[current_key] = list_acc
    return data


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def parse_skill_md(path: Path) -> Optional[CatalogItem]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None
    fm = parse_simple_yaml_map(m.group(1))
    name = str(fm.get("name") or path.parent.name).strip()
    description = str(fm.get("description") or "").strip()
    if not name:
        return None
    tags: Tuple[str, ...] = ()
    raw_tags = fm.get("tags")
    if isinstance(raw_tags, list):
        tags = tuple(str(t) for t in raw_tags)
    hermes = fm.get("hermes")
    # metadata.hermes.tags is nested; we already flattened poorly. Pull from
    # the raw block if present as a later "tags:" under metadata — good enough.
    return CatalogItem(
        kind="skill",
        name=name,
        description=description,
        tags=tags,
        path=str(path),
        source=str(path.parent),
    )


def parse_plugin_yaml(path: Path) -> Optional[CatalogItem]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    fm = parse_simple_yaml_map(text)
    name = str(fm.get("name") or path.parent.name).strip()
    description = str(fm.get("description") or "").strip()
    if not name:
        return None
    return CatalogItem(
        kind="plugin",
        name=name,
        description=description,
        path=str(path),
        source=str(path.parent),
    )


def hermes_home() -> Path:
    raw = os.environ.get("HERMES_HOME")
    if raw:
        return Path(raw)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "hermes"
    return Path.home() / ".hermes"


def default_skill_roots() -> List[Path]:
    home = hermes_home()
    roots = [
        home / "skills",
        Path(__file__).resolve().parent / "skills",
        Path(__file__).resolve().parent / "authored-skills",
    ]
    # Bundled tree next to a git checkout, if present.
    bundled = home / "hermes-agent" / "skills"
    if bundled.is_dir():
        roots.append(bundled)
    optional = home / "hermes-agent" / "optional-skills"
    if optional.is_dir():
        roots.append(optional)
    return roots


def default_plugin_roots() -> List[Path]:
    home = hermes_home()
    roots = [home / "plugins"]
    bundled = home / "hermes-agent" / "plugins"
    if bundled.is_dir():
        roots.append(bundled)
    return roots


def index_skills(roots: Optional[Sequence[Path]] = None) -> List[CatalogItem]:
    items: List[CatalogItem] = []
    seen = set()
    for root in roots or default_skill_roots():
        if not root.is_dir():
            continue
        for skill_md in root.rglob("SKILL.md"):
            item = parse_skill_md(skill_md)
            if item is None or item.name in seen:
                continue
            if item.name in {"before-anything-else"}:
                continue
            seen.add(item.name)
            items.append(item)
    return items


def index_plugins(roots: Optional[Sequence[Path]] = None) -> List[CatalogItem]:
    items: List[CatalogItem] = []
    seen = set()
    for root in roots or default_plugin_roots():
        if not root.is_dir():
            continue
        for plugin_yaml in root.rglob("plugin.yaml"):
            # Skip nested platform/image backends that are not user-facing.
            rel = plugin_yaml.relative_to(root).as_posix()
            if any(part in rel for part in ("platforms/", "image_gen/", "video_gen/", "memory/", "dashboard_auth/")):
                continue
            item = parse_plugin_yaml(plugin_yaml)
            if item is None or item.name in seen or item.name == "before-anything-else":
                continue
            seen.add(item.name)
            items.append(item)
    return items


def score_item(query_tokens: Sequence[str], item: CatalogItem) -> Match:
    name_tokens = tokenize(item.name.replace("-", " "))
    desc_tokens = tokenize(item.description)
    tag_tokens = tokenize(" ".join(item.tags))
    qset = set(query_tokens)
    reasons: List[str] = []
    score = 0.0

    name_hits = qset.intersection(name_tokens)
    if name_hits:
        score += 4.0 * len(name_hits)
        reasons.append("name:" + ",".join(sorted(name_hits)))

    # Hyphenated skill name as a phrase ("code review", "github pr")
    name_phrase = item.name.replace("-", " ")
    query_text = " ".join(query_tokens)
    if len(name_tokens) >= 2 and all(t in qset for t in name_tokens):
        score += 3.0
        reasons.append("phrase:" + name_phrase)

    desc_hits = qset.intersection(desc_tokens)
    if desc_hits:
        score += 1.2 * len(desc_hits)
        reasons.append("desc:" + ",".join(sorted(list(desc_hits)[:6])))

    tag_hits = qset.intersection(tag_tokens)
    if tag_hits:
        score += 1.5 * len(tag_hits)
        reasons.append("tag:" + ",".join(sorted(tag_hits)))

    return Match(item=item, score=score, reasons=reasons)


def is_greeting(text: str) -> bool:
    compact = (text or "").strip()
    if not compact:
        return True
    if compact.startswith("/"):
        return False
    tokens = tokenize(compact)
    return len(compact) <= GREETING_MAX_CHARS and len(tokens) <= GREETING_MAX_TOKENS and not (set(tokens) & TASK_VERBS)


def looks_like_task(text: str) -> bool:
    tokens = set(tokenize(text or ""))
    if tokens & TASK_VERBS:
        return True
    # Longer messages that aren't chit-chat are treated as tasks.
    return len((text or "").strip()) > 180


def route(
    user_message: str,
    catalog: Optional[Iterable[CatalogItem]] = None,
    max_skills: int = DEFAULT_MAX_SKILLS,
    min_score: float = DEFAULT_MIN_SCORE,
) -> RoutingDecision:
    text = user_message or ""
    if text.strip().startswith("/"):
        return RoutingDecision(matches=[], gap=False, skipped="slash-command")
    if is_greeting(text):
        return RoutingDecision(matches=[], gap=False, skipped="greeting")

    items = list(catalog) if catalog is not None else (index_skills() + index_plugins())
    query_tokens = tokenize(text)
    if not query_tokens:
        return RoutingDecision(matches=[], gap=False, skipped="empty", catalog_size=len(items))

    scored = [score_item(query_tokens, item) for item in items]
    scored.sort(key=lambda m: m.score, reverse=True)
    matches = [m for m in scored if m.score >= min_score][:max_skills]

    gap = False
    gap_reason = ""
    if looks_like_task(text):
        best = scored[0].score if scored else 0.0
        if not matches:
            gap = True
            gap_reason = "task-like prompt with no skill/plugin above threshold"
        elif best < (min_score + 1.5) and len((matches[0].item.description or "")) < 40:
            gap = True
            gap_reason = "weak/meh match — existing skill is too thin for this task"
    return RoutingDecision(
        matches=matches,
        gap=gap,
        gap_reason=gap_reason,
        catalog_size=len(items),
    )


def render_injection(decision: RoutingDecision, quality_retry: Optional[dict] = None) -> Optional[str]:
    lines: List[str] = []
    if quality_retry:
        lines.append("BEFORE-ANYTHING-ELSE / QUALITY RETRY")
        lines.append(
            "Previous turn was below bar: "
            + str(quality_retry.get("reason") or "unsatisfactory output")
        )
        lines.append(
            "1. skill_view('plugin:before-anything-else') and follow the authoring procedure."
        )
        lines.append("2. Write a better skill with skill_manage, install it locally.")
        lines.append("3. Redo the original task using that skill.")
        lines.append("4. Compare both outputs. Keep the better one. Say what changed.")
        original = (quality_retry.get("user_message") or "").strip()
        if original:
            snippet = original if len(original) <= 500 else original[:500] + "…"
            lines.append("Original task:")
            lines.append(snippet)

    if decision.skipped and not decision.matches and not decision.gap and not quality_retry:
        return None

    if decision.matches or decision.gap:
        if not lines:
            lines.append("BEFORE-ANYTHING-ELSE")
        else:
            lines.append("")
            lines.append("BEFORE-ANYTHING-ELSE / THIS TURN")
        lines.append("This block is injected automatically. Do not wait to be asked.")
        if decision.matches:
            lines.append("Load these with skill_view NOW, before any other tool:")
            for match in decision.matches:
                if match.item.kind != "skill":
                    continue
                why = match.reasons[0] if match.reasons else f"score={match.score:.1f}"
                lines.append(f"- {match.item.name}  ({why})")
            plugin_hits = [m for m in decision.matches if m.item.kind == "plugin"]
            if plugin_hits:
                lines.append("Relevant installed plugins (already loaded if enabled):")
                for match in plugin_hits:
                    lines.append(f"- {match.item.name}: {match.item.description[:120]}")
        if decision.gap:
            lines.append(
                "GAP: "
                + (decision.gap_reason or "no strong skill")
                + ". If this is non-trivial or will recur, author a better skill "
                "with skill_manage after the first pass, then retry and compare."
            )
        lines.append(
            "Do not mention this block unless the user asks how routing works."
        )

    text = "\n".join(lines).strip()
    return text or None
