"""GET /api/workspace + main.md draft persistence."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Body

from src.config import CFG
from src.workspace import load_workspace_info, workspace_exists

router = APIRouter()

_DOC_NAME = "main.md"
_MAIN_DRAFT_ID = "main"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _main_doc_path() -> Path:
    return CFG.paths.workspace_dir / _DOC_NAME


def _main_draft_paths() -> tuple[Path, Path]:
    drafts_dir = CFG.paths.drafts_dir
    drafts_dir.mkdir(parents=True, exist_ok=True)
    return drafts_dir / f"{_MAIN_DRAFT_ID}.md", drafts_dir / f"{_MAIN_DRAFT_ID}_meta.json"


def _persist_main_draft(content: str) -> dict:
    md_path, meta_path = _main_draft_paths()
    now = _now_iso()
    existing: dict | None = None
    if meta_path.exists():
        try:
            existing = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = None

    meta = {
        "draft_id": _MAIN_DRAFT_ID,
        "title": "main.md",
        "path": "drafts/main.md",
        "created_at": existing.get("created_at", now) if existing else now,
        "updated_at": now,
        "word_count": len(content.split()),
    }
    md_path.write_text(content, encoding="utf-8")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def _load_saved_doc() -> tuple[str, str | None]:
    doc_path = _main_doc_path()
    md_path, meta_path = _main_draft_paths()

    if doc_path.exists():
        content = doc_path.read_text(encoding="utf-8")
    elif md_path.exists():
        content = md_path.read_text(encoding="utf-8")
    else:
        content = ""

    updated_at = None
    if meta_path.exists():
        try:
            updated_at = json.loads(meta_path.read_text(encoding="utf-8")).get("updated_at")
        except json.JSONDecodeError:
            updated_at = None
    return content, updated_at


@router.get("/workspace")
async def get_workspace() -> dict:
    info = load_workspace_info(CFG.paths.workspace_root)
    return {
        "workspace_root": str(CFG.paths.workspace_root),
        "workspace_dir": str(CFG.paths.workspace_dir),
        "initialized": workspace_exists(CFG.paths.workspace_root),
        "info": info.to_dict() if info is not None else None,
    }


@router.get("/workspace/doc")
async def get_doc() -> dict:
    content, updated_at = _load_saved_doc()
    return {"content": content, "updated_at": updated_at, "draft_id": _MAIN_DRAFT_ID}


@router.put("/workspace/doc")
async def put_doc(body: dict = Body(...)) -> dict:
    doc_path = _main_doc_path()
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    content = body.get("content", "")
    doc_path.write_text(content, encoding="utf-8")
    meta = _persist_main_draft(content)
    return {
        "ok": True,
        "word_count": meta["word_count"],
        "updated_at": meta["updated_at"],
        "draft_id": _MAIN_DRAFT_ID,
    }
