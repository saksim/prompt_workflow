"""Explicit, read-only adapters for personal conversation history.

Nothing is scanned at import time. Callers must opt in and choose the Codex
home or exported file they want to read. Only user messages and final agent
messages are converted; tool output and reasoning are deliberately ignored.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
from typing import Literal, cast

from _prompt_core import HistoryRecord


HistoryScope = Literal["archived", "active", "all"]


def default_codex_home() -> Path:
    """Return the current OS user's conventional Codex data directory."""
    configured = os.environ.get("CODEX_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".codex"


def load_codex_history(
    codex_home: str | Path | None = None,
    *,
    scope: HistoryScope = "archived",
    max_sessions: int | None = 50,
    source: str = "codex",
) -> tuple[HistoryRecord, ...]:
    """Read selected local Codex JSONL logs without modifying or resuming them.

    This adapter follows the current rollout JSONL event shape and intentionally
    reads only ``event_msg`` user/final-agent messages. It is an explicit local
    import, not cross-account authentication or a background sync service.
    """
    if scope not in {"archived", "active", "all"}:
        raise ValueError("scope must be 'archived', 'active', or 'all'")
    if max_sessions is not None and max_sessions < 1:
        raise ValueError("max_sessions must be positive or None")
    label = _required_text(source, "source")
    root = Path(codex_home).expanduser() if codex_home else default_codex_home()
    if not root.is_dir():
        raise FileNotFoundError(f"Codex data directory not found: {root}")

    enabled = {
        "archived": ("archived_sessions",),
        "active": ("sessions",),
        "all": ("archived_sessions", "sessions"),
    }[scope]
    files = sorted(
        (
            (path.stat().st_mtime, directory, path)
            for directory in enabled
            for path in (root / directory).rglob("*.jsonl")
            if path.is_file()
        ),
        reverse=True,
    )
    selected = files if max_sessions is None else files[:max_sessions]
    return tuple(
        record
        for _, directory, path in selected
        for record in _records_from_rollout(
            path,
            source=f"{label}:{'archived' if directory == 'archived_sessions' else 'active'}",
        )
    )


def save_history_records(
    records: Iterable[HistoryRecord],
    path: str | Path,
) -> Path:
    """Save canonical records as UTF-8 JSONL using an atomic replacement."""
    materialized = tuple(records)
    if any(not isinstance(record, HistoryRecord) for record in materialized):
        raise TypeError("records must contain HistoryRecord instances")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_text(
        "".join(
            json.dumps(asdict(record), ensure_ascii=False) + "\n"
            for record in materialized
        ),
        encoding="utf-8",
    )
    temporary.replace(target)
    return target


def load_history_records(path: str | Path) -> tuple[HistoryRecord, ...]:
    """Load canonical records from either a JSON array or JSONL file."""
    source = Path(path)
    text = source.read_text(encoding="utf-8")
    if not text.strip():
        return ()
    values: object = (
        json.loads(text)
        if text.lstrip().startswith("[")
        else [json.loads(line) for line in text.splitlines() if line.strip()]
    )
    if not isinstance(values, list):
        raise TypeError("history export must be a JSON array or JSONL objects")
    return tuple(
        _record_from_mapping(_mapping(value, "history record")) for value in values
    )


@dataclass(slots=True)
class RolloutState:
    session_id: str
    source: str
    turn_id: str = ""
    user: str = ""
    assistant: str = ""
    occurred_at: str = ""
    sequence: int = 0

    def consume(self, row: Mapping[str, object]) -> HistoryRecord | None:
        payload = _optional_mapping(row.get("payload"))
        if payload is None:
            return None
        envelope = _text_value(row.get("type"))
        if envelope == "session_meta":
            self.session_id = (
                _text_value(payload.get("id"))
                or _text_value(payload.get("session_id"))
                or self.session_id
            )
            return None
        if envelope != "event_msg":
            return None

        kind = _text_value(payload.get("type"))
        if kind == "task_started":
            record = self.flush()
            self.turn_id = _text_value(payload.get("turn_id"))
            return record
        if kind == "user_message":
            record = self.flush()
            self.user = _text_value(payload.get("message"))
            self.occurred_at = _text_value(row.get("timestamp"))
            return record
        if kind == "agent_message" and self.user:
            phase = _text_value(payload.get("phase"))
            if phase in {"", "final", "final_answer"}:
                self.assistant = _text_value(payload.get("message"))
        return None

    def flush(self) -> HistoryRecord | None:
        if not self.user:
            return None
        self.sequence += 1
        identity = self.turn_id or f"turn-{self.sequence:04d}"
        record = HistoryRecord(
            f"{self.session_id}:{identity}:{self.sequence:04d}",
            self.user,
            self.assistant,
            context_id=self.session_id,
            source=self.source,
            occurred_at=self.occurred_at,
        )
        self.user = self.assistant = self.occurred_at = ""
        return record


def _records_from_rollout(path: Path, *, source: str) -> tuple[HistoryRecord, ...]:
    state = RolloutState(path.stem.removeprefix("rollout-"), source)
    records: list[HistoryRecord] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            row = _json_mapping(line)
            if row is not None and (record := state.consume(row)) is not None:
                records.append(record)
    if (record := state.flush()) is not None:
        records.append(record)
    return tuple(records)


def _record_from_mapping(raw: Mapping[str, object]) -> HistoryRecord:
    return HistoryRecord(
        _text_value(raw.get("record_id")),
        _text_value(raw.get("user")),
        _text_value(raw.get("assistant")),
        _text_value(raw.get("feedback")),
        _text_value(raw.get("context_id")),
        _text_value(raw.get("source")),
        _text_value(raw.get("occurred_at")),
    )


def _json_mapping(line: str) -> Mapping[str, object] | None:
    try:
        value: object = json.loads(line)
    except json.JSONDecodeError:
        return None
    return _optional_mapping(value)


def _mapping(value: object, name: str) -> Mapping[str, object]:
    result = _optional_mapping(value)
    if result is None:
        raise TypeError(f"{name} must be a JSON object")
    return result


def _optional_mapping(value: object) -> Mapping[str, object] | None:
    return cast(Mapping[str, object], value) if isinstance(value, dict) else None


def _text_value(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _required_text(value: str, name: str) -> str:
    cleaned = _text_value(value)
    if not cleaned:
        raise ValueError(f"{name} must be a non-empty string")
    return cleaned


__all__ = [
    "HistoryScope",
    "default_codex_home",
    "load_codex_history",
    "load_history_records",
    "save_history_records",
]
