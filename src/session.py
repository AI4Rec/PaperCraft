"""Agent session management.

Persists multi-turn conversation sessions to the workspace ``sessions/`` directory.
Each session is a JSON file at ``sessions/{session_id}.json``.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import CFG


def _sessions_dir() -> Path:
    d = CFG.paths.sessions_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _session_path(session_id: str) -> Path:
    return _sessions_dir() / f"{session_id}.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Data models ──────────────────────────────────────────────────────────────


@dataclass
class SessionInfo:
    session_id: str
    name: str
    agent_provider: str
    created_at: str
    updated_at: str
    turn_count: int


@dataclass
class SessionTurn:
    turn_id: str
    question: str
    answer: str
    evidence_bundle_id: str | None
    agent_trace: list[dict] | None
    created_at: str


def _info_from_dict(d: dict[str, Any]) -> SessionInfo:
    return SessionInfo(
        session_id=d["session_id"],
        name=d["name"],
        agent_provider=d.get("agent_provider", "claude_code"),
        created_at=d["created_at"],
        updated_at=d["updated_at"],
        turn_count=len(d.get("turns", [])),
    )


# ── Public API ───────────────────────────────────────────────────────────────


def create_session(
    name: str,
    agent_provider: str = "claude_code",
) -> SessionInfo:
    """Create a new session and persist it."""
    session_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    data: dict[str, Any] = {
        "session_id": session_id,
        "name": name,
        "agent_provider": agent_provider,
        "created_at": now,
        "updated_at": now,
        "turns": [],
    }
    path = _session_path(session_id)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return _info_from_dict(data)


def load_session(session_id: str) -> dict[str, Any] | None:
    """Load a full session with all turns. Returns None if not found."""
    path = _session_path(session_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def list_sessions() -> list[SessionInfo]:
    """List all sessions (metadata only, no turns)."""
    sessions: list[SessionInfo] = []
    for path in sorted(_sessions_dir().glob("*.json"), reverse=True):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            sessions.append(_info_from_dict(d))
        except (json.JSONDecodeError, KeyError):
            continue
    return sessions


def delete_session(session_id: str) -> bool:
    """Delete a session. Returns True if deleted."""
    path = _session_path(session_id)
    if not path.exists():
        return False
    path.unlink()
    return True


def add_turn(
    session_id: str,
    question: str,
    answer: str = "",
    evidence_bundle_id: str | None = None,
    agent_trace: list[dict] | None = None,
) -> SessionTurn:
    """Append a turn to an existing session."""
    path = _session_path(session_id)
    if not path.exists():
        raise FileNotFoundError(f"Session not found: {session_id}")

    data = json.loads(path.read_text(encoding="utf-8"))
    now = _now_iso()
    turn: dict[str, Any] = {
        "turn_id": uuid.uuid4().hex[:8],
        "question": question,
        "answer": answer,
        "evidence_bundle_id": evidence_bundle_id,
        "agent_trace": agent_trace,
        "created_at": now,
    }
    data.setdefault("turns", []).append(turn)
    data["updated_at"] = now
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return SessionTurn(**turn)
