"""Batch structured md/tex ingest pipeline."""

from __future__ import annotations

import shutil
from pathlib import Path

from src.config import CFG
from src.index.metadata_store import MetadataStore
from src.index.vector_store import VectorStore
from src.ingestion.text_embedder import TextEmbedder
from src.pipeline.ingest_text import run_ingest_text

_INDEX_PATH = CFG.paths.index_dir / "text_index.faiss"
_CHUNKS_PATH = CFG.paths.chunks_dir / "all_chunks.json"


def run_ingest_text_all(source_paths: list[Path], clean: bool = False) -> dict:
    if clean:
        for path in (CFG.paths.index_dir, CFG.paths.chunks_dir, CFG.paths.structures_dir):
            if path.exists():
                shutil.rmtree(path)
                print(f"[clean] 已删除 {path}")

    print("[init] 加载 TextEmbedder …")
    shared_embedder = TextEmbedder()

    if clean or not (_INDEX_PATH.exists() and _CHUNKS_PATH.exists()):
        print("[init] 新建文本索引 …")
        shared_vs = VectorStore(dim=shared_embedder.dim)
        shared_ms = MetadataStore()
    else:
        print("[init] 从磁盘加载文本索引 …")
        shared_vs = VectorStore.load(_INDEX_PATH)
        shared_ms = MetadataStore.load(_CHUNKS_PATH)

    results: list[dict] = []
    skipped: list[str] = []
    for i, source_path in enumerate(source_paths):
        paper_id = source_path.stem
        overwrite = clean and i == 0
        try:
            stat = run_ingest_text(
                source_path,
                paper_id=paper_id,
                overwrite=overwrite,
                embedder=shared_embedder,
                vector_store=shared_vs,
                metadata_store=shared_ms,
            )
            results.append(stat)
        except ValueError:
            print(f"[skip] {paper_id}：已入库，跳过")
            skipped.append(paper_id)
    return {"results": results, "skipped": skipped}
