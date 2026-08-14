"""before-anything-else — Hermes plugin.

Fires on every user turn via pre_llm_call (the actual intercept point).
Inbound Hermes webhooks cannot do this: they start a *new* agent run.
"""

from __future__ import annotations

import os
from pathlib import Path

from .quality import assess
from .router import render_injection, route
from .state import append_decision, format_last, pop_retry, write_retry

PLUGIN_DIR = Path(__file__).resolve().parent
SKILL_MD = PLUGIN_DIR / "skills" / "before-anything-else" / "SKILL.md"


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def on_pre_llm_call(
    session_id: str = "",
    user_message: str = "",
    conversation_history=None,
    is_first_turn: bool = False,
    model: str = "",
    platform: str = "",
    **kwargs,
):
    del conversation_history, is_first_turn, model, kwargs
    try:
        pending = pop_retry()
        decision = route(
            user_message,
            max_skills=_env_int("BAE_MAX_SKILLS", 5),
            min_score=_env_float("BAE_MIN_SCORE", 2.5),
        )
        append_decision(
            {
                "event": "pre_llm_call",
                "session_id": session_id,
                "platform": platform,
                "skipped": decision.skipped,
                "gap": decision.gap,
                "gap_reason": decision.gap_reason,
                "catalog_size": decision.catalog_size,
                "matches": [
                    {
                        "kind": m.item.kind,
                        "name": m.item.name,
                        "score": round(m.score, 2),
                        "reasons": m.reasons,
                    }
                    for m in decision.matches
                ],
                "had_quality_retry": bool(pending),
                "user_preview": (user_message or "")[:240],
            }
        )
        text = render_injection(decision, quality_retry=pending)
        if not text:
            return None
        return {"context": text}
    except Exception:
        return None


def on_post_llm_call(
    session_id: str = "",
    user_message: str = "",
    assistant_response: str = "",
    conversation_history=None,
    model: str = "",
    platform: str = "",
    **kwargs,
):
    del conversation_history, model, kwargs
    try:
        reason = assess(user_message, assistant_response)
        append_decision(
            {
                "event": "post_llm_call",
                "session_id": session_id,
                "platform": platform,
                "below_bar": bool(reason),
                "reason": reason or "",
                "reply_chars": len(assistant_response or ""),
            }
        )
        if reason:
            write_retry(
                {
                    "session_id": session_id,
                    "reason": reason,
                    "user_message": user_message,
                }
            )
    except Exception:
        return None
    return None


def _bae_command(raw_args: str) -> str:
    del raw_args
    return format_last()


def register(ctx):
    ctx.register_hook("pre_llm_call", on_pre_llm_call)
    ctx.register_hook("post_llm_call", on_post_llm_call)
    if SKILL_MD.is_file():
        ctx.register_skill(
            "before-anything-else",
            SKILL_MD,
            description="Author a better skill, retry the task, compare outputs.",
        )
    ctx.register_command(
        "bae",
        _bae_command,
        description="Show the last before-anything-else routing decision.",
    )
