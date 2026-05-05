"""Session management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.session import add_turn, create_session, delete_session, list_sessions, load_session

router = APIRouter()


class CreateSessionRequest(BaseModel):
    name: str
    agent_provider: str = "claude_code"


class AddTurnRequest(BaseModel):
    question: str
    answer: str = ""
    evidence_bundle_id: str | None = None
    agent_trace: list[dict] | None = None


@router.get("/sessions")
async def list_sessions_endpoint() -> dict:
    sessions = list_sessions()
    return {
        "sessions": [
            {
                "session_id": s.session_id,
                "name": s.name,
                "agent_provider": s.agent_provider,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
                "turn_count": s.turn_count,
            }
            for s in sessions
        ]
    }


@router.post("/sessions", status_code=201)
async def create_session_endpoint(req: CreateSessionRequest) -> dict:
    info = create_session(req.name, agent_provider=req.agent_provider)
    return {
        "session_id": info.session_id,
        "name": info.name,
        "agent_provider": info.agent_provider,
    }


@router.get("/sessions/{session_id}")
async def get_session(session_id: str) -> dict:
    data = load_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="session not found")
    return data


@router.delete("/sessions/{session_id}")
async def delete_session_endpoint(session_id: str) -> dict:
    ok = delete_session(session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="session not found")
    return {"deleted": True}


@router.post("/sessions/{session_id}/turns", status_code=201)
async def add_turn_endpoint(session_id: str, req: AddTurnRequest) -> dict:
    try:
        turn = add_turn(
            session_id,
            req.question,
            answer=req.answer,
            evidence_bundle_id=req.evidence_bundle_id,
            agent_trace=req.agent_trace,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="session not found")
    return {
        "turn_id": turn.turn_id,
        "question": turn.question,
        "created_at": turn.created_at,
    }
