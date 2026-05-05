"""Parse md/tex files into section-aware paragraph units."""

from __future__ import annotations

import re
from pathlib import Path

from src.ingestion.structured_text_models import ContentUnitRecord, PaperStructure, SectionRecord


_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TEX_HEADING_PATTERNS = [
    (re.compile(r"^\\section\{(.+?)\}\s*$"), 1),
    (re.compile(r"^\\subsection\{(.+?)\}\s*$"), 2),
    (re.compile(r"^\\subsubsection\{(.+?)\}\s*$"), 3),
]
_LATEX_COMMAND_RE = re.compile(r"\\[A-Za-z@]+(?:\[[^\]]*\])?\{([^{}]*)\}")
_LATEX_INLINE_RE = re.compile(r"\\[A-Za-z@]+")
_MULTISPACE_RE = re.compile(r"\s+")


def normalize_section_type(title: str) -> str:
    lowered = title.lower()
    if "abstract" in lowered:
        return "abstract"
    if "intro" in lowered:
        return "introduction"
    if "background" in lowered or "prelim" in lowered:
        return "background"
    if "method" in lowered or "approach" in lowered or "model" in lowered:
        return "method"
    if "experiment" in lowered or "evaluation" in lowered or "setup" in lowered:
        return "experiment_setup"
    if "result" in lowered or "analysis" in lowered:
        return "result"
    if "discussion" in lowered or "limitation" in lowered:
        return "discussion"
    if "conclusion" in lowered:
        return "conclusion"
    if "appendix" in lowered:
        return "appendix"
    return "body"


def parse_structured_text(path: Path, paper_id: str | None = None) -> PaperStructure:
    paper_path = path.resolve()
    source_text = paper_path.read_text(encoding="utf-8")
    inferred_paper_id = paper_id or paper_path.stem
    fmt = paper_path.suffix.lower().lstrip(".")
    title = paper_path.stem
    if fmt == "md":
        sections, units, maybe_title = _parse_markdown(source_text, inferred_paper_id, str(paper_path))
    elif fmt == "tex":
        sections, units, maybe_title = _parse_tex(source_text, inferred_paper_id, str(paper_path))
    else:
        raise ValueError(f"Unsupported structured text format: {paper_path.suffix}")
    if maybe_title:
        title = maybe_title
    return PaperStructure(
        paper_id=inferred_paper_id,
        title=title,
        source_path=str(paper_path),
        source_format=fmt,
        sections=sections,
        units=units,
    )


def _parse_markdown(text: str, paper_id: str, source_path: str) -> tuple[list[SectionRecord], list[ContentUnitRecord], str | None]:
    lines = text.splitlines()
    sections: list[SectionRecord] = []
    units: list[ContentUnitRecord] = []
    current_titles: dict[int, str] = {}
    current_section_id: str | None = None
    current_section_path = ""
    current_section_type = "body"
    section_stack: dict[int, str] = {}
    section_order = 0
    unit_order = 0
    section_unit_order = 0
    first_heading: str | None = None
    block_buffer: list[str] = []

    def flush_block() -> None:
        nonlocal unit_order, section_unit_order
        raw = "\n".join(block_buffer).strip()
        block_buffer.clear()
        if not raw:
            return
        unit_type = "list_block" if all(_is_list_line(line) for line in raw.splitlines()) else "paragraph"
        clean = _clean_markdown_text(raw)
        if not clean:
            return
        unit_id = f"{paper_id}_u{unit_order}"
        prev_id = units[-1].unit_id if units else None
        unit = ContentUnitRecord(
            unit_id=unit_id,
            paper_id=paper_id,
            section_id=current_section_id,
            section_path=current_section_path,
            section_type=current_section_type,
            unit_type=unit_type,
            raw_text=raw,
            clean_text=clean,
            order_in_paper=unit_order,
            order_in_section=section_unit_order,
            prev_unit_id=prev_id,
            next_unit_id=None,
            source_path=source_path,
            source_anchor=f"{current_section_path or 'root'}#u{section_unit_order}",
        )
        if units:
            units[-1].next_unit_id = unit.unit_id
        units.append(unit)
        unit_order += 1
        section_unit_order += 1

    for line in lines:
        heading_match = _MD_HEADING_RE.match(line.strip())
        if heading_match:
            flush_block()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            first_heading = first_heading or title
            current_titles = {k: v for k, v in current_titles.items() if k < level}
            current_titles[level] = title
            current_section_path = " / ".join(current_titles[k] for k in sorted(current_titles))
            current_section_type = normalize_section_type(title)
            section_id = f"{paper_id}_s{section_order}"
            parent_id = section_stack.get(level - 1)
            section_stack[level] = section_id
            section_stack = {k: v for k, v in section_stack.items() if k <= level}
            sections.append(
                SectionRecord(
                    section_id=section_id,
                    paper_id=paper_id,
                    parent_section_id=parent_id,
                    title=title,
                    level=level,
                    section_path=current_section_path,
                    section_type=current_section_type,
                    order_in_paper=section_order,
                )
            )
            current_section_id = section_id
            section_order += 1
            section_unit_order = 0
            continue
        if not line.strip():
            flush_block()
            continue
        block_buffer.append(line)
    flush_block()
    return sections, units, first_heading


def _parse_tex(text: str, paper_id: str, source_path: str) -> tuple[list[SectionRecord], list[ContentUnitRecord], str | None]:
    lines = text.splitlines()
    sections: list[SectionRecord] = []
    units: list[ContentUnitRecord] = []
    current_titles: dict[int, str] = {}
    current_section_id: str | None = None
    current_section_path = ""
    current_section_type = "body"
    section_stack: dict[int, str] = {}
    section_order = 0
    unit_order = 0
    section_unit_order = 0
    first_heading: str | None = None
    block_buffer: list[str] = []
    env_stack: list[str] = []

    def flush_block() -> None:
        nonlocal unit_order, section_unit_order
        raw = "\n".join(block_buffer).strip()
        block_buffer.clear()
        if not raw:
            return
        clean = _clean_tex_text(raw)
        if not clean:
            return
        unit_type = "list_block" if all(_is_list_line(line) for line in raw.splitlines()) else "paragraph"
        unit_id = f"{paper_id}_u{unit_order}"
        prev_id = units[-1].unit_id if units else None
        unit = ContentUnitRecord(
            unit_id=unit_id,
            paper_id=paper_id,
            section_id=current_section_id,
            section_path=current_section_path,
            section_type=current_section_type,
            unit_type=unit_type,
            raw_text=raw,
            clean_text=clean,
            order_in_paper=unit_order,
            order_in_section=section_unit_order,
            prev_unit_id=prev_id,
            next_unit_id=None,
            source_path=source_path,
            source_anchor=f"{current_section_path or 'root'}#u{section_unit_order}",
        )
        if units:
            units[-1].next_unit_id = unit.unit_id
        units.append(unit)
        unit_order += 1
        section_unit_order += 1

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_block()
            continue
        begin_match = re.match(r"^\\begin\{(.+?)\}", stripped)
        end_match = re.match(r"^\\end\{(.+?)\}", stripped)
        if begin_match:
            env_stack.append(begin_match.group(1))
            continue
        if end_match:
            if env_stack and env_stack[-1] == end_match.group(1):
                env_stack.pop()
            continue
        heading = _match_tex_heading(stripped)
        if heading is not None:
            flush_block()
            level, title = heading
            first_heading = first_heading or title
            current_titles = {k: v for k, v in current_titles.items() if k < level}
            current_titles[level] = title
            current_section_path = " / ".join(current_titles[k] for k in sorted(current_titles))
            current_section_type = normalize_section_type(title)
            section_id = f"{paper_id}_s{section_order}"
            parent_id = section_stack.get(level - 1)
            section_stack[level] = section_id
            section_stack = {k: v for k, v in section_stack.items() if k <= level}
            sections.append(
                SectionRecord(
                    section_id=section_id,
                    paper_id=paper_id,
                    parent_section_id=parent_id,
                    title=title,
                    level=level,
                    section_path=current_section_path,
                    section_type=current_section_type,
                    order_in_paper=section_order,
                )
            )
            current_section_id = section_id
            section_order += 1
            section_unit_order = 0
            continue
        caption_match = re.match(r"^\\caption\{(.+?)\}\s*$", stripped)
        if caption_match:
            caption_raw = caption_match.group(1).strip()
            caption_clean = _clean_tex_text(caption_raw)
            if caption_clean:
                unit_type = "figure_caption" if env_stack and env_stack[-1] == "figure" else "table_caption" if env_stack and env_stack[-1] == "table" else "paragraph"
                unit_id = f"{paper_id}_u{unit_order}"
                prev_id = units[-1].unit_id if units else None
                unit = ContentUnitRecord(
                    unit_id=unit_id,
                    paper_id=paper_id,
                    section_id=current_section_id,
                    section_path=current_section_path,
                    section_type=current_section_type,
                    unit_type=unit_type,
                    raw_text=caption_raw,
                    clean_text=caption_clean,
                    order_in_paper=unit_order,
                    order_in_section=section_unit_order,
                    prev_unit_id=prev_id,
                    next_unit_id=None,
                    source_path=source_path,
                    source_anchor=f"{current_section_path or 'root'}#u{section_unit_order}",
                )
                if units:
                    units[-1].next_unit_id = unit.unit_id
                units.append(unit)
                unit_order += 1
                section_unit_order += 1
            continue
        if stripped.startswith("\\") and not _looks_like_content_command(stripped):
            continue
        block_buffer.append(line)
    flush_block()
    return sections, units, first_heading


def _match_tex_heading(line: str) -> tuple[int, str] | None:
    for pattern, level in _TEX_HEADING_PATTERNS:
        match = pattern.match(line)
        if match:
            return level, match.group(1).strip()
    return None


def _is_list_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith(("-", "*", "+")) or bool(re.match(r"^\d+\.\s+", stripped))


def _clean_markdown_text(text: str) -> str:
    cleaned = re.sub(r"`([^`]+)`", r"\1", text)
    cleaned = re.sub(r"[*_~>#-]+", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    return _MULTISPACE_RE.sub(" ", cleaned).strip()


def _clean_tex_text(text: str) -> str:
    cleaned = text
    cleaned = cleaned.replace("~", " ")
    cleaned = cleaned.replace("\\%", "%").replace("\\_", "_").replace("\\&", "&")
    cleaned = _LATEX_COMMAND_RE.sub(r"\1", cleaned)
    cleaned = re.sub(r"\$([^$]+)\$", r"\1", cleaned)
    cleaned = _LATEX_INLINE_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("{", " ").replace("}", " ")
    return _MULTISPACE_RE.sub(" ", cleaned).strip()


def _looks_like_content_command(line: str) -> bool:
    return line.startswith("\\item")
