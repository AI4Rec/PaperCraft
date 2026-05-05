"""Minimal evidence-card model and conversion helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(slots=True)
class EvidenceCard:
    card_id: str
    paper_id: str
    chunk_id: str
    section: str
    source_anchor: str
    unit_type: str
    section_type: str
    evidence_type: str
    support_strength: str
    raw_text: str
    excerpt: str
    zh_explanation: str
    zh_writing_suggestion: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_evidence_type(result: dict[str, Any]) -> str:
    section_type = (result.get("section_type") or "").lower()
    text = (result.get("raw_text") or result.get("content") or "").lower()

    _RESULT_KW = ("result", "results", "improve", "improved", "outperform", "accuracy")
    _CLAIM_KW = ("we propose", "we present", "we introduce", "our method", "we develop", "our approach")

    # 基于 section_type 的主判断
    if section_type in ("result", "experiment_setup"):
        return "实验结果支持"
    if section_type in ("method", "introduction"):
        if any(kw in text for kw in _CLAIM_KW):
            return "作者明确陈述"
    if section_type == "abstract":
        if any(kw in text for kw in _RESULT_KW):
            return "实验结果支持"
        if any(kw in text for kw in _CLAIM_KW):
            return "作者明确陈述"

    # 无 section_type 或 section_type 未命中时，退回关键词匹配
    if any(kw in text for kw in _RESULT_KW):
        return "实验结果支持"
    if any(kw in text for kw in _CLAIM_KW):
        return "作者明确陈述"

    return "推断/归纳"


def classify_support_strength(result: dict[str, Any], evidence_type: str = "") -> str:
    score = float(result.get("score", result.get("final_score", 0.0)) or 0.0)
    section_type = (result.get("section_type") or "").lower()

    # 推断/归纳类证据上限为 supported，不会是 direct
    if evidence_type == "推断/归纳":
        if score >= 0.5:
            return "supported"
        return "indirect"

    # 实验结果：section_type = result/experiment_setup 时阈值更宽松
    if evidence_type == "实验结果支持":
        if section_type in ("result", "experiment_setup"):
            return "direct" if score >= 0.65 else "supported" if score >= 0.3 else "indirect"
        return "direct" if score >= 0.75 else "supported" if score >= 0.35 else "indirect"

    # 作者明确陈述：method/introduction 中的直接陈述
    if evidence_type == "作者明确陈述":
        if section_type in ("method", "introduction"):
            return "direct" if score >= 0.7 else "supported" if score >= 0.35 else "indirect"
        return "direct" if score >= 0.75 else "supported" if score >= 0.35 else "indirect"

    # 默认
    return "direct" if score >= 0.75 else "supported" if score >= 0.35 else "indirect"


def to_chinese_explanation(result: dict[str, Any]) -> str:
    text = (result.get("raw_text") or result.get("content") or "").strip()
    if not text:
        return ""
    return f"该证据主要说明：{text[:220]}"


def to_writing_suggestion(result: dict[str, Any], evidence_type: str) -> str:
    text = (result.get("raw_text") or result.get("content") or "").strip()
    if not text:
        return ""
    shortened = text[:180]
    if evidence_type == "实验结果支持":
        return f"可写作：相关结果表明，{shortened}"
    if evidence_type == "作者明确陈述":
        return f"可写作：该文明确指出，{shortened}"
    return f"可写作：结合文中描述，可以概括为，{shortened}"


def build_evidence_cards(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for index, result in enumerate(results, start=1):
        evidence_type = classify_evidence_type(result)
        raw_text = result.get("raw_text") or result.get("content") or ""
        card = EvidenceCard(
            card_id=f"card_{index}",
            paper_id=result.get("paper_id", ""),
            chunk_id=result.get("chunk_id", result.get("figure_id", "")),
            section=result.get("section", ""),
            source_anchor=result.get("source_anchor", ""),
            unit_type=result.get("unit_type", ""),
            section_type=result.get("section_type", ""),
            evidence_type=evidence_type,
            support_strength=classify_support_strength(result, evidence_type),
            raw_text=raw_text,
            excerpt=(result.get("content") or raw_text)[:240],
            zh_explanation=to_chinese_explanation(result),
            zh_writing_suggestion=to_writing_suggestion(result, evidence_type),
        )
        cards.append(card.to_dict())
    return cards
