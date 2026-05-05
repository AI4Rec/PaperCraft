"""GET /api/papers + GET /api/papers/{paper_id}"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from src.config import CFG
from src.index.metadata_store import MetadataStore

router = APIRouter()

_COMBINED_CHUNKS_PATH: Path = CFG.paths.chunks_dir / "all_chunks.json"
_STRUCTURES_DIR: Path = CFG.paths.structures_dir


def _paper_summary_from_structure(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "paper_id": data.get("paper_id", path.stem.replace("_structure", "")),
        "title": data.get("title", ""),
        "source_path": data.get("source_path", ""),
        "source_format": data.get("source_format", ""),
        "sections": len(data.get("sections", [])),
        "content_units": len(data.get("units", [])),
    }


@router.get("/papers")
async def list_papers() -> dict:
    """返回已入库论文列表；若有结构化元数据则返回更丰富摘要。"""
    papers: list[dict] = []
    if _STRUCTURES_DIR.exists():
        for path in sorted(_STRUCTURES_DIR.glob("*_structure.json")):
            try:
                papers.append(_paper_summary_from_structure(path))
            except Exception:
                continue
        if papers:
            return {
                "paper_ids": [paper["paper_id"] for paper in papers],
                "papers": papers,
            }

    if not _COMBINED_CHUNKS_PATH.exists():
        return {"paper_ids": [], "papers": []}
    try:
        ms = MetadataStore.load(_COMBINED_CHUNKS_PATH)
        ids = ms.paper_ids()
        return {
            "paper_ids": ids,
            "papers": [{"paper_id": paper_id} for paper_id in ids],
        }
    except Exception:
        return {"paper_ids": [], "papers": []}


@router.get("/papers/{paper_id}")
async def get_paper(paper_id: str) -> dict:
    structure_path = _STRUCTURES_DIR / f"{paper_id}_structure.json"
    if not structure_path.exists():
        raise HTTPException(status_code=404, detail="paper not found")
    return json.loads(structure_path.read_text(encoding="utf-8"))
