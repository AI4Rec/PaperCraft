"""FTS5 BM25 全文检索器，接口与 TextRetriever 一致。"""

from __future__ import annotations

from typing import Any

from src.config import CFG
from src.index.fts_index import FtsIndex
from src.index.metadata_store import MetadataStore


class FtsRetriever:
    """基于 SQLite FTS5 的 BM25 全文检索器。"""

    def __init__(self, fts_index: FtsIndex, metadata_store: MetadataStore) -> None:
        self._fts = fts_index
        self._ms = metadata_store

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        paper_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """BM25 全文检索，返回格式与 TextRetriever.retrieve() 一致。"""
        k = top_k or CFG.retriever.top_k
        search_k = k * 10 if paper_id else k

        hits = self._fts.search(query, top_k=search_k, paper_id=paper_id)

        results: list[dict[str, Any]] = []
        rank = 1
        for int_id, bm25_score in hits:
            chunk = self._ms.get(int_id)
            results.append({
                "rank": rank,
                "score": bm25_score,
                "chunk_id": chunk.get("id", ""),
                "paper_id": chunk.get("paper_id", ""),
                "modality": chunk.get("modality", "text"),
                "page": chunk.get("page", -1),
                "content": chunk.get("content", ""),
                "section": chunk.get("section", ""),
                "source_anchor": chunk.get("source_anchor", ""),
                "unit_type": chunk.get("unit_type", ""),
                "section_type": chunk.get("section_type", ""),
                "raw_text": chunk.get("raw_text", ""),
            })
            rank += 1
            if len(results) >= k:
                break

        return results
