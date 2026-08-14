"""Post-turn quality heuristics. Observer only — cannot rewrite the same turn."""

from __future__ import annotations

import re
from typing import Optional

WEASEL = (
    "i would",
    "you could",
    "you should",
    "here's a plan",
    "here is a plan",
    "i'll do that next",
    "i will do that next",
    "let me know if",
    "as an ai",
    "i cannot actually",
    "in a real environment",
)

ACTION_HINTS = {
    "build", "create", "write", "implement", "fix", "run", "test", "install",
    "deploy", "publish", "generate", "scrape", "review", "refactor", "debug",
}


def assess(user_message: str, assistant_response: str) -> Optional[str]:
    """Return a short reason if the reply looks below bar, else None."""
    user = (user_message or "").strip()
    reply = (assistant_response or "").strip()
    if not user or not reply:
        return None

    user_l = user.lower()
    reply_l = reply.lower()
    wants_action = any(re.search(rf"\b{re.escape(v)}\b", user_l) for v in ACTION_HINTS)

    if wants_action and any(w in reply_l for w in WEASEL) and len(reply) < 900:
        return "action request answered with a plan/weasel instead of doing the work"

    if wants_action and len(reply) < 80:
        return "action request got a suspiciously short final reply"

    if "```" not in reply and any(k in user_l for k in ("write a skill", "create a skill", "author a skill")):
        return "skill-authoring request produced no fenced content"

    return None
