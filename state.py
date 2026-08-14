"""On-disk decision log + pending quality-retry flag."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def hermes_home() -> Path:
    raw = os.environ.get("HERMES_HOME")
    if raw:
        return Path(raw)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "hermes"
    return Path.home() / ".hermes"


def data_dir() -> Path:
    path = hermes_home() / "before-anything-else"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_path() -> Path:
    return data_dir() / "decisions.jsonl"


def retry_path() -> Path:
    return data_dir() / "pending_retry.json"


def append_decision(payload: dict) -> None:
    row = {"ts": datetime.now(timezone.utc).isoformat(), **payload}
    with log_path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_retry(payload: dict) -> None:
    retry_path().write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def pop_retry() -> Optional[dict]:
    path = retry_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = None
    try:
        path.unlink()
    except OSError:
        pass
    return data if isinstance(data, dict) else None


def last_decision() -> Optional[dict]:
    path = log_path()
    if not path.is_file():
        return None
    last: Optional[dict] = None
    try:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    last = json.loads(line)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return None
    return last


def format_last(decision: Optional[dict] = None) -> str:
    row: Any = decision if decision is not None else last_decision()
    if not row:
        return "before-anything-else: no decisions logged yet."
    matches = row.get("matches") or []
    names = ", ".join(m.get("name", "?") for m in matches) or "(none)"
    return (
        f"before-anything-else @ {row.get('ts', '?')}\n"
        f"skipped: {row.get('skipped') or '-'}\n"
        f"gap: {row.get('gap')} {row.get('gap_reason') or ''}\n"
        f"matches: {names}\n"
        f"catalog: {row.get('catalog_size', '?')}"
    )
