"""Draft management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.draft import create_draft, delete_draft, list_drafts, load_draft, update_draft

router = APIRouter()


class CreateDraftRequest(BaseModel):
    title: str
    content: str = ""


class UpdateDraftRequest(BaseModel):
    content: str


@router.get("/drafts")
async def list_drafts_endpoint() -> dict:
    drafts = list_drafts()
    return {
        "drafts": [
            {
                "draft_id": d.draft_id,
                "title": d.title,
                "path": d.path,
                "word_count": d.word_count,
                "created_at": d.created_at,
                "updated_at": d.updated_at,
            }
            for d in drafts
        ]
    }


@router.post("/drafts", status_code=201)
async def create_draft_endpoint(req: CreateDraftRequest) -> dict:
    info = create_draft(req.title, content=req.content)
    return {
        "draft_id": info.draft_id,
        "title": info.title,
        "path": info.path,
    }


@router.get("/drafts/{draft_id}")
async def get_draft(draft_id: str) -> dict:
    data = load_draft(draft_id)
    if data is None:
        raise HTTPException(status_code=404, detail="draft not found")
    info = data["info"]
    return {
        "draft_id": info.draft_id,
        "title": info.title,
        "path": info.path,
        "word_count": info.word_count,
        "created_at": info.created_at,
        "updated_at": info.updated_at,
        "content": data["content"],
    }


@router.put("/drafts/{draft_id}")
async def update_draft_endpoint(draft_id: str, req: UpdateDraftRequest) -> dict:
    info = update_draft(draft_id, req.content)
    if info is None:
        raise HTTPException(status_code=404, detail="draft not found")
    return {
        "draft_id": info.draft_id,
        "title": info.title,
        "word_count": info.word_count,
        "updated_at": info.updated_at,
    }


@router.delete("/drafts/{draft_id}")
async def delete_draft_endpoint(draft_id: str) -> dict:
    ok = delete_draft(draft_id)
    if not ok:
        raise HTTPException(status_code=404, detail="draft not found")
    return {"deleted": True}
