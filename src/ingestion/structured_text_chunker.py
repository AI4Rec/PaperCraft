"""Build retrieval chunks from structured paper units."""

from __future__ import annotations

from src.ingestion.chunk_id import text_chunk_id
from src.ingestion.structured_text_models import PaperStructure


def build_structured_text_chunks(paper: PaperStructure) -> list[dict]:
    chunks: list[dict] = []
    for index, unit in enumerate(paper.units):
        chunks.append(
            {
                "id": text_chunk_id(paper.paper_id, index),
                "paper_id": paper.paper_id,
                "modality": "text",
                "content": unit.clean_text,
                "caption": "",
                "page": [-1],
                "section": unit.section_path,
                "start": unit.order_in_paper,
                "end": unit.order_in_paper,
                "embedding_text": [],
                "embedding_image": [],
                "unit_id": unit.unit_id,
                "unit_type": unit.unit_type,
                "section_type": unit.section_type,
                "source_path": unit.source_path,
                "source_anchor": unit.source_anchor,
                "raw_text": unit.raw_text,
            }
        )
    return chunks
