"""图像 Embedding 模块：基于 Qwen3-VL-Embedding-8B 的图像向量化。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import faiss
import numpy as np
import torch
import torch.nn.functional as F
from transformers.modeling_outputs import ModelOutput
from transformers.models.qwen3_vl.modeling_qwen3_vl import (
    Qwen3VLConfig,
    Qwen3VLModel,
    Qwen3VLPreTrainedModel,
)
from transformers.models.qwen3_vl.processing_qwen3_vl import Qwen3VLProcessor

from src.config import CFG


@dataclass
class Qwen3VLForEmbeddingOutput(ModelOutput):
    """Qwen3-VL embedding head output."""

    last_hidden_state: torch.FloatTensor | None = None
    attention_mask: torch.Tensor | None = None


class Qwen3VLForEmbedding(Qwen3VLPreTrainedModel):
    """Minimal embedding wrapper aligned with the official Qwen3-VL-Embedding script."""

    config_class = Qwen3VLConfig
    _checkpoint_conversion_mapping = {}
    accepts_loss_kwargs = False

    def __init__(self, config: Qwen3VLConfig):
        super().__init__(config)
        self.model = Qwen3VLModel(config)
        self.post_init()

    @property
    def language_model(self):
        return self.model.language_model

    @property
    def visual(self):
        return self.model.visual

    def forward(
        self,
        input_ids: torch.LongTensor | None = None,
        attention_mask: torch.Tensor | None = None,
        position_ids: torch.LongTensor | None = None,
        pixel_values: torch.Tensor | None = None,
        pixel_values_videos: torch.FloatTensor | None = None,
        image_grid_thw: torch.LongTensor | None = None,
        video_grid_thw: torch.LongTensor | None = None,
        **kwargs: Any,
    ) -> Qwen3VLForEmbeddingOutput:
        outputs = self.model(
            input_ids=input_ids,
            attention_mask=attention_mask,
            position_ids=position_ids,
            pixel_values=pixel_values,
            pixel_values_videos=pixel_values_videos,
            image_grid_thw=image_grid_thw,
            video_grid_thw=video_grid_thw,
            **kwargs,
        )
        return Qwen3VLForEmbeddingOutput(
            last_hidden_state=outputs.last_hidden_state,
            attention_mask=attention_mask,
        )


class ImageEmbedder:
    """基于 Qwen3-VL-Embedding-8B 的多模态 Embedder，支持图像批量编码与文本查询编码。

    Qwen3-VL-Embedding 统一向量空间：图像 encoder 与文本 encoder 共享同一空间（4096 维），
    因此文本 query 可以直接与图像 embedding 做 cosine / inner product 比较。

    与 CLIP 的区别：
        - 支持在图像 embedding 时融合 caption 文本，使 embedding 同时携带视觉与语义信息。
        - 向量维度更高（4096 vs 512），语义表达能力更强。
        - 采用 LLM 的 last-token pooling 提取 embedding，而非 projection head。

    为什么图像索引不能与文本索引混用？
        两者维度不同（4096 vs 1024）且 embedding 语义空间不同，混用会导致相似度无意义。
    """

    # 推荐的 instruction 前缀（按 embedding 模型惯例）
    _IMAGE_INSTRUCTION = "Represent this image for retrieval."
    _TEXT_INSTRUCTION = "Represent the query for image retrieval:"
    _DEFAULT_IMAGE_BATCH_SIZE = 2

    def __init__(self, model_name: str | None = None) -> None:
        name = model_name or CFG.embedder.image_model_name or "Qwen/Qwen3-VL-Embedding-8B"
        # 优先使用本地模型快照
        model_path = CFG.paths.models_dir / name
        source = str(model_path) if model_path.exists() else name
        print(f"  [ImageEmbedder] model={source}")

        self._model = Qwen3VLForEmbedding.from_pretrained(
            source,
            dtype=torch.float16,
            device_map={"": "cuda:0"} if torch.cuda.is_available() else "cpu",
            trust_remote_code=True,
        )
        self._processor = Qwen3VLProcessor.from_pretrained(source, padding_side="right")
        self._model.eval()
        # device_map="auto" 时取第一个参数所在设备，用于输入张量迁移
        self._device = next(self._model.parameters()).device
        self._validate_embedding_dim()

    @property
    def dim(self) -> int:
        return CFG.embedder.image_embedding_dim

    def _validate_embedding_dim(self) -> None:
        """校验配置维度与模型实际输出维度一致，避免索引维度漂移。"""
        config = self._model.config
        actual_dim = getattr(config.text_config, "hidden_size", None)
        vision_dim = getattr(config.vision_config, "out_hidden_size", None)
        expected_dim = CFG.embedder.image_embedding_dim

        if actual_dim is None:
            raise ValueError("无法从 Qwen3-VL 配置中解析 image embedding 维度")
        if vision_dim is not None and vision_dim != actual_dim:
            raise ValueError(
                f"Qwen3-VL 配置异常：text hidden_size={actual_dim}, "
                f"vision out_hidden_size={vision_dim}"
            )
        if actual_dim != expected_dim:
            raise ValueError(
                f"image_embedding_dim 配置错误：config.yml={expected_dim}, "
                f"模型实际输出维度={actual_dim}"
            )

    @staticmethod
    def _last_token_pool(
        last_hidden_state: torch.Tensor,
        attention_mask: torch.Tensor,
    ) -> torch.Tensor:
        """提取每条序列最后一个有效 token 的向量。"""
        flipped_mask = attention_mask.flip(dims=[1])
        last_one_pos = flipped_mask.argmax(dim=1)
        col = attention_mask.shape[1] - last_one_pos - 1
        row = torch.arange(last_hidden_state.shape[0], device=last_hidden_state.device)
        return last_hidden_state[row, col]

    def _build_conversation(
        self,
        *,
        text: str | None = None,
        image: Any | None = None,
        instruction: str,
    ) -> list[dict[str, Any]]:
        """Build a single text/image conversation compatible with Qwen3VLProcessor."""
        content: list[dict[str, Any]] = []
        if image is not None:
            content.append({"type": "image", "image": image})
        content.append({"type": "text", "text": text or "NULL"})
        return [
            {"role": "system", "content": [{"type": "text", "text": instruction}]},
            {"role": "user", "content": content},
        ]

    def _prepare_batch_inputs(
        self,
        conversations: list[list[dict[str, Any]]],
        images: list[Any] | None = None,
    ) -> dict[str, torch.Tensor]:
        texts = self._processor.apply_chat_template(
            conversations,
            add_generation_prompt=True,
            tokenize=False,
        )
        inputs = self._processor(
            text=texts,
            images=images,
            return_tensors="pt",
            padding=True,
            truncation=True,
        )
        return {k: v.to(self._device) for k, v in inputs.items()}

    def encode_images(
        self,
        images: list,
        captions: list[str] | None = None,
        batch_size: int | None = None,
    ) -> np.ndarray:
        """批量编码 PIL 图像，返回 L2 归一化后的 (n, dim) float32 矩阵。

        当提供 captions 时，embedding 会同时融合图像视觉内容与文本描述，
        可以使用 caption_merged（原始 caption + QwenVL 生成描述）来丰富语义表达。

        Args:
            images:    PIL 图像列表。
            captions:  可选，与 images 等长的 caption 列表（建议使用 caption_merged）。
                       若为 None 或某条为空，则仅用视觉内容 embedding。
            batch_size: 每批编码数量，默认取 CFG.embedder.batch_size // 8（8B 模型较大）。

        Returns:
            (n, dim) float32 矩阵，L2 归一化，可直接用于 IndexFlatIP cosine 检索。
        """
        # 8B 模型显存占用大，默认批次远小于文本 embedder
        bs = batch_size or self._DEFAULT_IMAGE_BATCH_SIZE
        all_vecs: list[np.ndarray] = []

        for i in range(0, len(images), bs):
            batch_imgs = images[i : i + bs]
            batch_caps = captions[i : i + bs] if captions else [None] * len(batch_imgs)

            conversations = []
            for img, cap in zip(batch_imgs, batch_caps):
                query_text = f"Caption: {cap}" if cap else None
                conversations.append(
                    self._build_conversation(
                        text=query_text,
                        image=img,
                        instruction=self._IMAGE_INSTRUCTION,
                    )
                )
            inputs = self._prepare_batch_inputs(conversations, images=batch_imgs)

            with torch.no_grad():
                outputs = self._model(**inputs)

            embs = self._last_token_pool(outputs.last_hidden_state, inputs["attention_mask"])
            all_vecs.append(embs.float().cpu().numpy().astype("float32"))
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        result = np.vstack(all_vecs)
        faiss.normalize_L2(result)
        return result

    def encode_texts(self, texts: list[str], batch_size: int | None = None) -> np.ndarray:
        """批量编码文本列表（用于 caption 向量化），返回 L2 归一化后的 (n, dim) 矩阵。"""
        bs = batch_size or CFG.embedder.batch_size
        all_vecs: list[np.ndarray] = []

        for i in range(0, len(texts), bs):
            batch = texts[i : i + bs]
            conversations = [
                self._build_conversation(
                    text=t,
                    instruction=self._TEXT_INSTRUCTION,
                )
                for t in batch
            ]
            inputs = self._prepare_batch_inputs(conversations)

            with torch.no_grad():
                outputs = self._model(**inputs)

            embs = self._last_token_pool(outputs.last_hidden_state, inputs["attention_mask"])
            all_vecs.append(embs.float().cpu().numpy().astype("float32"))

        result = np.vstack(all_vecs)
        return F.normalize(torch.from_numpy(result), p=2, dim=-1).cpu().numpy().astype("float32")

    def encode_text_query(self, query: str) -> np.ndarray:
        """将文本 query 映射到图像共享空间，返回 (1, dim) 向量。"""
        return self.encode_texts([query])

    def release(self) -> None:
        """释放模型，回收 GPU 显存。"""
        import gc

        self._model = None
        self._processor = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        print("[ImageEmbedder] 模型已释放")
