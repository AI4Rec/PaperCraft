"""Structured paper models for md/tex ingestion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class SectionRecord:
    section_id: str
    paper_id: str
    parent_section_id: str | None
    title: str
    level: int
    section_path: str
    section_type: str
    order_in_paper: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ContentUnitRecord:
    unit_id: str
    paper_id: str
    section_id: str | None
    section_path: str
    section_type: str
    unit_type: str
    raw_text: str
    clean_text: str
    order_in_paper: int
    order_in_section: int
    prev_unit_id: str | None
    next_unit_id: str | None
    source_path: str
    source_anchor: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PaperStructure:
    paper_id: str
    title: str
    source_path: str
    source_format: str
    sections: list[SectionRecord] = field(default_factory=list)
    units: list[ContentUnitRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "paper_id": self.paper_id,
            "title": self.title,
            "source_path": self.source_path,
            "source_format": self.source_format,
            "sections": [section.to_dict() for section in self.sections],
            "units": [unit.to_dict() for unit in self.units],
        }
