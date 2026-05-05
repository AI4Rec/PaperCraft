"""文本 Embedding 模块：基于 FlagEmbedding BGEM3FlagModel 的文本向量化。"""

from __future__ import annotations

import gc
import threading

import faiss
import numpy as np
import torch

from src.config import CFG


def _select_torch_device() -> str:
    """优先使用 CUDA，其次回退到 CPU。"""
    return "cuda" if torch.cuda.is_available() else "cpu"


class TextEmbedder:
    """基于 BGE-M3 的文本 Embedder（dense retrieval）。"""

    def __init__(self, model_name: str | None = None) -> None:
        from FlagEmbedding import BGEM3FlagModel

        name = model_name or CFG.embedder.text_model_name
        model_path = CFG.paths.models_dir / name
        use_fp16 = torch.cuda.is_available()
        source = str(model_path) if model_path.exists() else name
        device = _select_torch_device()
        self._model = BGEM3FlagModel(source, use_fp16=use_fp16, devices=[device])
        self._lock = threading.Lock()
        print(f"  [embedder] model={source}, device={device}, fp16={use_fp16}")

    @property
    def dim(self) -> int:
        return CFG.embedder.embedding_dim

    def _encode_dense(self, texts: list[str], batch_size: int) -> np.ndarray:
        """Encode texts and return normalized dense vectors."""
        with self._lock:
            output = self._model.encode(
                texts,
                batch_size=batch_size,
                max_length=512,
                return_dense=True,
                return_sparse=False,
                return_colbert_vecs=False,
            )
        embeddings = np.array(output["dense_vecs"], dtype="float32")
        faiss.normalize_L2(embeddings)
        return embeddings

    def encode(self, texts: list[str]) -> np.ndarray:
        """批量编码文本，返回 L2 归一化后的 (n, dim) float32 矩阵。"""
        return self._encode_dense(texts, batch_size=CFG.embedder.batch_size)

    def encode_query(self, query: str) -> np.ndarray:
        """编码单条查询，返回 (1, dim) 归一化向量。"""
        return self._encode_dense([query], batch_size=1)

    def release(self) -> None:
        """释放模型，回收 GPU 显存。"""
        del self._model
        self._model = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        print("[TextEmbedder] 模型已释放")
