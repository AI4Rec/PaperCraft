"""Query service: shared resource management and core retrieval."""

from __future__ import annotations

from pathlib import Path

from src.config import CFG
from src.index.fts_index import FtsIndex
from src.index.metadata_store import MetadataStore
from src.index.vector_store import VectorStore
from src.ingestion.text_embedder import TextEmbedder
from src.retrieval.fts_retriever import FtsRetriever
from src.retrieval.fusion import reciprocal_rank_fusion
from src.retrieval.image_retriever import ImageRetriever
from src.retrieval.multi_doc_ranker import rank_multi_doc
from src.retrieval.reranker import Reranker
from src.retrieval.text_retriever import TextRetriever

_INDEX_PATH = CFG.paths.index_dir / "text_index.faiss"
_CAPTION_BGE_INDEX_PATH = CFG.paths.index_dir / "caption_index_bge.faiss"
_LEGACY_CAPTION_INDEX_PATH = CFG.paths.index_dir / "caption_index.faiss"
_COMBINED_CHUNKS_PATH: Path = CFG.paths.chunks_dir / "all_chunks.json"
_IMAGE_INDEX_PATH = CFG.paths.index_dir / "image_index.faiss"
_IMAGE_METADATA_PATH = CFG.paths.index_dir / "image_metadata.json"
_FTS_DB_PATH = CFG.paths.index_dir / "fts5.db"


def flatten_dual_results(retrieval: dict[str, list[dict]]) -> list[dict]:
    """按展示约定拍平双赛道结果：text 在前，figure 在后。"""
    return retrieval.get("text_results", []) + retrieval.get("figure_results", [])


class QueryService:
    """持有 query 运行所需资源，并暴露核心检索能力。"""

    def __init__(
        self,
        vs: VectorStore,
        ms: MetadataStore,
        embedder: TextEmbedder,
        reranker: Reranker | None = None,
        img_retriever: ImageRetriever | None = None,
        caption_vs: VectorStore | None = None,
        fts_index: FtsIndex | None = None,
    ) -> None:
        self._embedder = embedder
        self._vs = vs
        self._caption_vs = caption_vs
        self.text_retriever = TextRetriever(vs, ms, embedder)
        self.reranker = reranker
        self.img_retriever = img_retriever
        self.caption_retriever = TextRetriever(caption_vs, ms, embedder) if caption_vs else None
        self._ms = ms
        self._fts_index = fts_index
        self.fts_retriever = FtsRetriever(fts_index, ms) if fts_index else None

    @property
    def embedder(self) -> TextEmbedder:
        return self._embedder

    @staticmethod
    def from_disk() -> "QueryService":
        """从磁盘加载所有资源，构造 service 实例。"""
        if not _INDEX_PATH.exists():
            raise FileNotFoundError(f"索引不存在：{_INDEX_PATH}\n请先运行 ingest 命令。")
        if not _COMBINED_CHUNKS_PATH.exists():
            raise FileNotFoundError(
                f"Chunk 文件不存在：{_COMBINED_CHUNKS_PATH}\n请先运行 ingest 命令。"
            )

        vs = VectorStore.load(_INDEX_PATH)
        ms = MetadataStore.load(_COMBINED_CHUNKS_PATH)
        embedder = TextEmbedder()

        reranker = None
        rerank_cfg = CFG.reranker
        if rerank_cfg.enabled:
            reranker_local = CFG.paths.models_dir / rerank_cfg.model_name
            reranker_source = str(reranker_local) if reranker_local.exists() else rerank_cfg.model_name
            reranker = Reranker(model_name=reranker_source)

        img_retriever = ImageRetriever.load_if_available(
            index_path=_IMAGE_INDEX_PATH,
            metadata_path=_IMAGE_METADATA_PATH,
        )

        caption_vs = None
        if _CAPTION_BGE_INDEX_PATH.exists():
            caption_vs = VectorStore.load(_CAPTION_BGE_INDEX_PATH)
        elif _LEGACY_CAPTION_INDEX_PATH.exists():
            caption_vs = VectorStore.load(_LEGACY_CAPTION_INDEX_PATH)

        fts_index = None
        if CFG.retriever.hybrid_enabled:
            if _FTS_DB_PATH.exists():
                fts_index = FtsIndex(_FTS_DB_PATH)
            else:
                print(f"[warn] hybrid_enabled=True but FTS5 index not found: {_FTS_DB_PATH}")

        return QueryService(
            vs,
            ms,
            embedder,
            reranker=reranker,
            img_retriever=img_retriever,
            caption_vs=caption_vs,
            fts_index=fts_index,
        )

    def retrieve_core(
        self,
        question: str,
        top_k: int,
        paper_id: str | None,
        skip_rerank: bool = False,
        figure_top_k: int | None = None,
    ) -> dict[str, list[dict]]:
        """检索主干：text 赛道 + figure 赛道（分离返回）。"""
        rerank_cfg = CFG.reranker
        retriever_cfg = CFG.retriever
        top_k_fig = figure_top_k if figure_top_k is not None else retriever_cfg.top_k_fig
        fetch_k_text = rerank_cfg.candidate_k if (rerank_cfg.enabled and not skip_rerank) else top_k

        vector_results = self.text_retriever.retrieve(
            question,
            top_k=fetch_k_text,
            paper_id=paper_id,
        )

        if retriever_cfg.hybrid_enabled and self.fts_retriever is not None:
            fts_fetch_k = max(fetch_k_text, retriever_cfg.hybrid_fts_top_k)
            fts_results = self.fts_retriever.retrieve(
                question,
                top_k=fts_fetch_k,
                paper_id=paper_id,
            )
            text_results = reciprocal_rank_fusion(
                [vector_results, fts_results],
                k=retriever_cfg.hybrid_rrf_k,
                top_k=fetch_k_text,
            )
        else:
            text_results = vector_results

        text_results = [r for r in text_results if r.get("modality") != "figure"]
        if paper_id is None and text_results:
            text_results = rank_multi_doc(text_results, strategy="max")

        if (
            not skip_rerank
            and rerank_cfg.enabled
            and self.reranker is not None
            and text_results
        ):
            text_results = self.reranker.rerank(question, text_results, top_k=top_k)
        else:
            text_results = text_results[:top_k]

        figure_results: list[dict] = []
        if self.img_retriever is not None:
            caption_hits: list[dict] = []
            if self.caption_retriever is not None:
                caption_hits = self.caption_retriever.retrieve(
                    question,
                    top_k=top_k_fig,
                    paper_id=paper_id,
                )

            figure_results = self.img_retriever.retrieve_with_caption_hits(
                question,
                caption_hits=caption_hits,
                top_k=top_k_fig,
                paper_id=paper_id,
                alpha=CFG.retriever.figure_alpha,
                beta=CFG.retriever.figure_beta,
            )
            figure_results = figure_results[:top_k_fig]

        for i, r in enumerate(text_results, 1):
            r["rank"] = i
        for i, r in enumerate(figure_results, 1):
            r["rank"] = i

        return {
            "text_results": text_results,
            "figure_results": figure_results,
        }

    def close(self) -> None:
        """释放当前 service 持有的可释放资源。"""
        if self._embedder is not None:
            try:
                self._embedder.release()
            except Exception:
                pass
        if self._fts_index is not None:
            self._fts_index.close()
        self.text_retriever = None
        self.caption_retriever = None
        self.reranker = None
        self.img_retriever = None
        self.fts_retriever = None
        self._fts_index = None
        self._ms = None
        self._embedder = None
        self._vs = None
        self._caption_vs = None
