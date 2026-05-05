"""Structured md/tex ingest pipeline."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from src.config import CFG
from src.index.fts_index import FtsIndex
from src.index.metadata_store import MetadataStore
from src.index.vector_store import VectorStore
from src.ingestion.structured_text_chunker import build_structured_text_chunks
from src.ingestion.structured_text_parser import parse_structured_text
from src.ingestion.text_embedder import TextEmbedder

_INDEX_PATH = CFG.paths.index_dir / "text_index.faiss"
_COMBINED_CHUNKS_PATH = CFG.paths.chunks_dir / "all_chunks.json"
_FTS_DB_PATH = CFG.paths.index_dir / "fts5.db"


def _per_paper_chunks_path(paper_id: str) -> Path:
    return CFG.paths.chunks_dir / f"{paper_id}_chunks.json"


def _per_paper_structure_path(paper_id: str) -> Path:
    return CFG.paths.structures_dir / f"{paper_id}_structure.json"


def run_ingest_text(
    source_path: Path,
    paper_id: str,
    overwrite: bool = False,
    embedder: TextEmbedder | None = None,
    vector_store: VectorStore | None = None,
    metadata_store: MetadataStore | None = None,
    on_progress: Callable[[str, str], None] | None = None,
) -> dict:
    if not source_path.exists():
        raise FileNotFoundError(f"Source file does not exist: {source_path}")
    if source_path.suffix.lower() not in {".md", ".tex"}:
        raise ValueError(f"Unsupported text source: {source_path.suffix}")

    CFG.paths.structures_dir.mkdir(parents=True, exist_ok=True)
    CFG.paths.chunks_dir.mkdir(parents=True, exist_ok=True)
    CFG.paths.index_dir.mkdir(parents=True, exist_ok=True)

    index_exists = _INDEX_PATH.exists()
    chunks_exists = _COMBINED_CHUNKS_PATH.exists()
    if not overwrite and index_exists != chunks_exists:
        raise RuntimeError(
            "索引文件和合并 chunks 文件状态不一致，请检查并手动清理后重试，或使用 --overwrite。"
        )
    if not overwrite and chunks_exists:
        existing_store = MetadataStore.load(_COMBINED_CHUNKS_PATH)
        existing_papers = {str(c.get("paper_id", "")) for c in existing_store.get_all()}
        if paper_id in existing_papers:
            raise ValueError(
                f"paper_id={paper_id!r} 已存在于 {_COMBINED_CHUNKS_PATH}。\n"
                "为避免重复入库，请改用 --overwrite 覆盖重建。"
            )

    if on_progress:
        on_progress("1/4", "解析结构化文本…")
    paper = parse_structured_text(source_path, paper_id=paper_id)

    if on_progress:
        on_progress("2/4", "构建段落级内容单元…")
    chunks = build_structured_text_chunks(paper)
    if not chunks:
        raise ValueError(f"未从文件中解析出可入库内容：{source_path}")

    if on_progress:
        on_progress("3/4", "向量化内容单元…")
    embedder = embedder or TextEmbedder()
    embeddings = embedder.encode([chunk["content"] for chunk in chunks])
    for chunk, emb in zip(chunks, embeddings):
        chunk["embedding_text"] = emb.tolist()

    if vector_store is not None and metadata_store is not None:
        vs = vector_store
        ms = metadata_store
    elif overwrite:
        vs = VectorStore(dim=embedder.dim)
        ms = MetadataStore()
    elif index_exists and chunks_exists:
        vs = VectorStore.load(_INDEX_PATH)
        ms = MetadataStore.load(_COMBINED_CHUNKS_PATH)
    else:
        vs = VectorStore(dim=embedder.dim)
        ms = MetadataStore()

    if on_progress:
        on_progress("4/4", "保存结构与索引…")
    chunk_ids = ms.add_chunks(chunks)
    vs.add(embeddings, chunk_ids)
    vs.save(_INDEX_PATH)
    ms.save(_COMBINED_CHUNKS_PATH)

    if CFG.retriever.hybrid_enabled:
        fts = FtsIndex(_FTS_DB_PATH)
        if overwrite:
            fts.drop_and_recreate()
        fts.create_table()
        fts.add_chunks(chunks, chunk_ids)
        fts.close()

    per_paper_ms = MetadataStore()
    per_paper_ms.add_chunks(chunks)
    per_paper_ms.save(_per_paper_chunks_path(paper_id))
    _per_paper_structure_path(paper_id).write_text(
        json.dumps(paper.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "paper_id": paper.paper_id,
        "title": paper.title,
        "sections": len(paper.sections),
        "content_units": len(paper.units),
        "chunks": len(chunks),
        "ntotal": vs.ntotal,
        "source_format": paper.source_format,
    }
