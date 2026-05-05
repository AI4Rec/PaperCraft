"""Draft management for the writing workspace.

Each draft is stored as two files:
- ``drafts/{draft_id}.md`` — the content (plain markdown)
- ``drafts/{draft_id}_meta.json`` — metadata (title, timestamps, word count)
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import CFG


def _drafts_dir() -> Path:
    d = CFG.paths.drafts_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Data model ───────────────────────────────────────────────────────────────


@dataclass
class DraftInfo:
    draft_id: str
    title: str
    path: str
    created_at: str
    updated_at: str
    word_count: int


def _info_from_meta(meta: dict[str, Any]) -> DraftInfo:
    return DraftInfo(
        draft_id=meta["draft_id"],
        title=meta["title"],
        path=meta.get("path", ""),
        created_at=meta["created_at"],
        updated_at=meta["updated_at"],
        word_count=meta.get("word_count", 0),
    )


# ── Public API ───────────────────────────────────────────────────────────────


def create_draft(title: str, content: str = "") -> DraftInfo:
    """Create a new draft and persist it."""
    drafts_dir = _drafts_dir()
    draft_id = uuid.uuid4().hex[:10]
    now = _now_iso()
    rel_path = f"drafts/{draft_id}.md"

    meta: dict[str, Any] = {
        "draft_id": draft_id,
        "title": title,
        "path": rel_path,
        "created_at": now,
        "updated_at": now,
        "word_count": len(content.split()),
    }

    md_path = drafts_dir / f"{draft_id}.md"
    meta_path = drafts_dir / f"{draft_id}_meta.json"

    md_path.write_text(content, encoding="utf-8")
    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return _info_from_meta(meta)


def load_draft(draft_id: str) -> dict[str, Any] | None:
    """Load a draft with content and metadata. Returns None if not found."""
    drafts_dir = _drafts_dir()
    md_path = drafts_dir / f"{draft_id}.md"
    meta_path = drafts_dir / f"{draft_id}_meta.json"

    if not meta_path.exists():
        return None

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    content = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
    return {"info": _info_from_meta(meta), "content": content}


def list_drafts() -> list[DraftInfo]:
    """List all drafts (metadata only)."""
    drafts: list[DraftInfo] = []
    for meta_path in sorted(_drafts_dir().glob("*_meta.json"), reverse=True):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            drafts.append(_info_from_meta(meta))
        except (json.JSONDecodeError, KeyError):
            continue
    return drafts


def update_draft(draft_id: str, content: str) -> DraftInfo | None:
    """Update draft content. Returns updated info or None if not found."""
    drafts_dir = _drafts_dir()
    md_path = drafts_dir / f"{draft_id}.md"
    meta_path = drafts_dir / f"{draft_id}_meta.json"

    if not meta_path.exists():
        return None

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    now = _now_iso()

    md_path.write_text(content, encoding="utf-8")
    meta["updated_at"] = now
    meta["word_count"] = len(content.split())
    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return _info_from_meta(meta)


def delete_draft(draft_id: str) -> bool:
    """Delete a draft and its metadata. Returns True if deleted."""
    drafts_dir = _drafts_dir()
    md_path = drafts_dir / f"{draft_id}.md"
    meta_path = drafts_dir / f"{draft_id}_meta.json"

    if not meta_path.exists():
        return False

    md_path.unlink(missing_ok=True)
    meta_path.unlink()
    return True
