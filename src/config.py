"""全局配置单例。

从项目根目录读取 config.yml，并结合当前工作区解析运行时路径。
所有模块通过 `from src.config import CFG` 获取配置。
"""

from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass
from typing import Any

import yaml

from src.workspace import resolve_workspace_root, workspace_app_dir

# 项目根目录（src/ 的父目录）
_ROOT = Path(__file__).resolve().parents[1]
_CONFIG_FILE = _ROOT / "config.yml"


def _load_yaml() -> dict[str, Any]:
    with open(_CONFIG_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass(frozen=True)
class _Paths:
    root: Path
    workspace_root: Path
    workspace_dir: Path
    pdf_dir: Path
    structures_dir: Path
    chunks_dir: Path
    index_dir: Path
    models_dir: Path
    docling_models_dir: Path | None
    drafts_dir: Path
    evidence_dir: Path
    links_path: Path
    sessions_dir: Path
    settings_dir: Path

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Paths":
        workspace_root = resolve_workspace_root(_ROOT)
        workspace_dir = workspace_app_dir(workspace_root)
        raw = d.get("docling_models_dir", "")
        return _Paths(
            root=_ROOT,
            workspace_root=workspace_root,
            workspace_dir=workspace_dir,
            pdf_dir=workspace_dir / d["pdf_dir"],
            structures_dir=workspace_dir / "database/structures",
            chunks_dir=workspace_dir / d["chunks_dir"],
            index_dir=workspace_dir / d["index_dir"],
            models_dir=_ROOT / d["models_dir"],
            docling_models_dir=_ROOT / raw if raw else None,
            drafts_dir=workspace_dir / "drafts",
            evidence_dir=workspace_dir / "evidence",
            links_path=workspace_dir / "draft_evidence_links.json",
            sessions_dir=workspace_dir / "sessions",
            settings_dir=workspace_dir / "settings",
        )


@dataclass(frozen=True)
class _Embedder:
    text_model_name: str
    batch_size: int
    embedding_dim: int
    image_model_name: str
    image_embedding_dim: int

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Embedder":
        return _Embedder(
            text_model_name=d["text_model_name"],
            batch_size=int(d["batch_size"]),
            embedding_dim=int(d["embedding_dim"]),
            image_model_name=d.get("image_model_name", ""),
            image_embedding_dim=int(d.get("image_embedding_dim", 4096)),
        )


@dataclass(frozen=True)
class _Chunker:
    chunk_size: int
    overlap_sentences: int
    min_chunk_size: int
    prepend_header: bool

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Chunker":
        return _Chunker(
            chunk_size=int(d["chunk_size"]),
            overlap_sentences=int(d["overlap_sentences"]),
            min_chunk_size=int(d.get("min_chunk_size", 100)),
            prepend_header=bool(d.get("prepend_header", True)),
        )


@dataclass(frozen=True)
class _Retriever:
    top_k: int
    top_k_fig: int
    figure_alpha: float
    figure_beta: float
    hybrid_enabled: bool
    hybrid_fusion_method: str
    hybrid_fts_top_k: int
    hybrid_rrf_k: int

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Retriever":
        return _Retriever(
            top_k=int(d["top_k"]),
            top_k_fig=int(d.get("top_k_fig", 2)),
            figure_alpha=float(d.get("figure_alpha", 0.8)),
            figure_beta=float(d.get("figure_beta", 0.5)),
            hybrid_enabled=bool(d.get("hybrid_enabled", False)),
            hybrid_fusion_method=d.get("hybrid_fusion_method", "rrf"),
            hybrid_fts_top_k=int(d.get("hybrid_fts_top_k", 20)),
            hybrid_rrf_k=int(d.get("hybrid_rrf_k", 60)),
        )


@dataclass(frozen=True)
class _Reranker:
    enabled: bool
    model_name: str
    candidate_k: int
    decompose_top_k: int

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Reranker":
        return _Reranker(
            enabled=bool(d.get("enabled", False)),
            model_name=d.get("model_name", "BAAI/bge-reranker-base"),
            candidate_k=int(d.get("candidate_k", 10)),
            decompose_top_k=int(d.get("decompose_top_k", 10)),
        )


@dataclass(frozen=True)
class _Guardrails:
    min_results: int
    min_top1_score: float
    min_total_chars: int

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Guardrails":
        return _Guardrails(
            min_results=int(d.get("min_results", 1)),
            min_top1_score=float(d.get("min_top1_score", 0.35)),
            min_total_chars=int(d.get("min_total_chars", 180)),
        )


@dataclass(frozen=True)
class _CaptionModel:
    model_dir: Path | None
    model_name: str
    adapter_path: Path | None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_CaptionModel":
        raw = d.get("model_dir", "")
        raw_adapter = d.get("adapter_path", "")
        return _CaptionModel(
            model_dir=_ROOT / raw if raw else None,
            model_name=d.get("model_name", "Qwen/Qwen3-VL-8B-Instruct"),
            adapter_path=_ROOT / raw_adapter if raw_adapter else None,
        )


@dataclass(frozen=True)
class _Config:
    paths: _Paths
    embedder: _Embedder
    chunker: _Chunker
    retriever: _Retriever
    reranker: _Reranker
    guardrails: _Guardrails
    caption_model: _CaptionModel

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "_Config":
        return _Config(
            paths=_Paths.from_dict(d["paths"]),
            embedder=_Embedder.from_dict(d["embedder"]),
            chunker=_Chunker.from_dict(d["chunker"]),
            retriever=_Retriever.from_dict(d["retriever"]),
            reranker=_Reranker.from_dict(d.get("reranker", {})),
            guardrails=_Guardrails.from_dict(d.get("guardrails", {})),
            caption_model=_CaptionModel.from_dict(d.get("caption_model", {})),
        )


CFG = _Config.from_dict(_load_yaml())
