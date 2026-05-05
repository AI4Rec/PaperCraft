"""RAG MCP Server — 让 Claude Code 通过 MCP protocol 调用 RAG 工具。

启动方式（由 Claude Code 通过 .mcp.json 自动管理）：
    python -m src.mcp_server
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# macOS faiss 需要 OMP_NUM_THREADS=1 避免 segfault
os.environ.setdefault("OMP_NUM_THREADS", "1")

from mcp.server.fastmcp import FastMCP

# ── 初始化 ─────────────────────────────────────────────────────────────────
# 确保项目根目录在 sys.path 中
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# 必须在 sys.path 设置之后再导入 src 模块
from src.config import CFG  # noqa: E402

mcp = FastMCP(
    "papercraft",
    instructions=(
        "面向论文写作的 RAG 工具集。"
        "提供论文入库、混合检索、证据卡生成、草稿与会话管理等能力。"
    ),
)

# ── 懒加载 QueryService ────────────────────────────────────────────────────
_service = None


def _get_service():
    global _service
    if _service is None:
        from src.query.service import QueryService
        _service = QueryService.from_disk()
    return _service


# ── Tool: retrieve ─────────────────────────────────────────────────────────
@mcp.tool()
def retrieve(
    question: str,
    top_k: int = 5,
    paper_id: str | None = None,
    draft_context: str | None = None,
) -> str:
    """从论文语料中检索与问题相关的证据。

    返回证据卡列表，每张卡包含：原文摘录、来源论文、章节位置、
    证据类型（作者明确陈述/实验结果支持/推断归纳）、
    证据强弱（direct/supported/indirect）、中文释义与写作建议。

    Args:
        question: 检索问题或关键词
        top_k: 返回结果数量（默认 5）
        paper_id: 限定在某篇论文内检索（可选）
        draft_context: 当前草稿上下文，辅助相关性判断（可选）
    """
    service = _get_service()
    retrieval = service.retrieve_core(question, top_k, paper_id)
    text_results = retrieval.get("text_results", [])

    from src.evidence_cards import build_evidence_cards
    cards = build_evidence_cards(text_results)

    # 持久化证据包
    from src.evidence_card_store import save_evidence_cards
    bundle = save_evidence_cards(
        cards,
        question=question,
        mode="retrieve",
        paper_id=paper_id,
    )

    return json.dumps({
        "cards": cards,
        "bundle_id": bundle.get("bundle_id") if bundle else None,
        "card_count": len(cards),
    }, ensure_ascii=False, indent=2)


# ── Tool: ingest_text ──────────────────────────────────────────────────────
@mcp.tool()
def ingest_text(
    source_path: str,
    paper_id: str | None = None,
    overwrite: bool = False,
) -> str:
    """将一篇 md/tex 论文入库，建立结构化索引。

    完成后该论文即可被 retrieve 工具检索。

    Args:
        source_path: 论文文件绝对路径（.md 或 .tex）
        paper_id: 论文 ID（可选，默认从文件名推断）
        overwrite: 是否覆盖已有同 ID 论文（默认 false）
    """
    from src.pipeline.ingest_text import run_ingest_text
    result = run_ingest_text(
        source_path=Path(source_path),
        paper_id=paper_id or Path(source_path).stem,
        overwrite=overwrite,
    )
    # 重新加载 service 以包含新索引
    global _service
    _service = None
    return json.dumps({
        "paper_id": result.get("paper_id"),
        "title": result.get("title"),
        "sections": result.get("sections"),
        "content_units": result.get("content_units"),
        "chunks": result.get("chunks"),
        "source_format": result.get("source_format"),
    }, ensure_ascii=False, indent=2)


# ── Tool: ingest_text_all ──────────────────────────────────────────────────
@mcp.tool()
def ingest_text_all(
    source_dir: str,
    clean: bool = False,
) -> str:
    """批量入库目录下所有 md/tex 论文。

    Args:
        source_dir: 包含论文的目录路径
        clean: 是否清空已有索引后重新入库（默认 false）
    """
    from src.pipeline.ingest_text_all import run_ingest_text_all
    source_paths = sorted(
        p for p in Path(source_dir).glob("*")
        if p.suffix in (".md", ".tex")
    )
    if not source_paths:
        return json.dumps({"error": f"目录中未找到 .md/.tex 文件: {source_dir}"})
    result = run_ingest_text_all(source_paths, clean=clean)
    global _service
    _service = None
    return json.dumps({
        "total": len(source_paths),
        "results": result.get("results", []),
        "skipped": result.get("skipped", []),
    }, ensure_ascii=False, indent=2)


# ── Tool: list_papers ──────────────────────────────────────────────────────
@mcp.tool()
def list_papers() -> str:
    """列出当前工作区中所有已入库的论文。

    返回每篇论文的 ID、标题、来源格式、章节数和内容单元数。
    """
    structures_dir = CFG.paths.structures_dir
    papers = []
    if structures_dir.exists():
        for path in sorted(structures_dir.glob("*_structure.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                papers.append({
                    "paper_id": data.get("paper_id", path.stem.replace("_structure", "")),
                    "title": data.get("title", ""),
                    "source_format": data.get("source_format", ""),
                    "sections": len(data.get("sections", [])),
                    "content_units": len(data.get("units", [])),
                })
            except Exception:
                continue
    return json.dumps({"papers": papers, "count": len(papers)}, ensure_ascii=False, indent=2)


# ── Tool: list_evidence ────────────────────────────────────────────────────
@mcp.tool()
def list_evidence() -> str:
    """列出当前工作区中所有已保存的证据包。

    返回每个证据包的 ID、生成时间、查询问题、卡片数量。
    """
    from src.evidence_card_store import list_evidence_bundles
    bundles = list_evidence_bundles()
    return json.dumps({"bundles": bundles, "count": len(bundles)}, ensure_ascii=False, indent=2)


# ── Tool: load_evidence ────────────────────────────────────────────────────
@mcp.tool()
def load_evidence(bundle_id: str) -> str:
    """加载指定证据包的完整内容，包含所有证据卡。

    Args:
        bundle_id: 证据包 ID
    """
    from src.evidence_card_store import load_evidence_bundle
    bundle = load_evidence_bundle(bundle_id)
    if bundle is None:
        return json.dumps({"error": f"证据包不存在: {bundle_id}"})
    return json.dumps(bundle, ensure_ascii=False, indent=2)


# ── Tool: workspace_status ─────────────────────────────────────────────────
@mcp.tool()
def workspace_status() -> str:
    """查看当前工作区状态：已入库论文数、索引状态、证据包数、草稿数等。"""
    structures_dir = CFG.paths.structures_dir
    paper_count = len(list(structures_dir.glob("*_structure.json"))) if structures_dir.exists() else 0

    index_dir = CFG.paths.index_dir
    has_faiss = (index_dir / "text_index.faiss").exists()
    has_fts = (index_dir / "fts5.db").exists()

    from src.evidence_card_store import list_evidence_bundles
    evidence_count = len(list_evidence_bundles())

    drafts_dir = CFG.paths.drafts_dir
    draft_count = len(list(drafts_dir.glob("*_meta.json"))) if drafts_dir.exists() else 0

    sessions_dir = CFG.paths.sessions_dir
    session_count = len(list(sessions_dir.glob("*.json"))) if sessions_dir.exists() else 0

    return json.dumps({
        "workspace_root": str(CFG.paths.workspace_root),
        "papers": paper_count,
        "index": {"faiss": has_faiss, "fts5": has_fts},
        "evidence_bundles": evidence_count,
        "drafts": draft_count,
        "sessions": session_count,
        "hybrid_enabled": CFG.retriever.hybrid_enabled,
    }, ensure_ascii=False, indent=2)


# ── Tool: draft_create ─────────────────────────────────────────────────────
@mcp.tool()
def draft_create(title: str, content: str = "") -> str:
    """创建新草稿。

    Args:
        title: 草稿标题
        content: 初始内容（Markdown 格式，可选）
    """
    from src.draft import create_draft
    info = create_draft(title, content)
    return json.dumps({
        "draft_id": info.draft_id,
        "title": info.title,
        "path": info.path,
    }, ensure_ascii=False, indent=2)


# ── Tool: draft_list ───────────────────────────────────────────────────────
@mcp.tool()
def draft_list() -> str:
    """列出所有草稿。"""
    from src.draft import list_drafts
    drafts = list_drafts()
    return json.dumps({
        "drafts": [
            {"draft_id": d.draft_id, "title": d.title, "word_count": d.word_count, "updated_at": d.updated_at}
            for d in drafts
        ],
        "count": len(drafts),
    }, ensure_ascii=False, indent=2)


# ── Tool: draft_read ───────────────────────────────────────────────────────
@mcp.tool()
def draft_read(draft_id: str) -> str:
    """读取草稿内容。

    Args:
        draft_id: 草稿 ID
    """
    from src.draft import load_draft
    data = load_draft(draft_id)
    if data is None:
        return json.dumps({"error": f"草稿不存在: {draft_id}"})
    return json.dumps(data, ensure_ascii=False, indent=2)


# ── Tool: draft_update ─────────────────────────────────────────────────────
@mcp.tool()
def draft_update(draft_id: str, content: str) -> str:
    """更新草稿内容。

    Args:
        draft_id: 草稿 ID
        content: 新内容（Markdown 格式）
    """
    from src.draft import update_draft
    info = update_draft(draft_id, content)
    if info is None:
        return json.dumps({"error": f"草稿不存在: {draft_id}"})
    return json.dumps({
        "draft_id": info.draft_id,
        "title": info.title,
        "word_count": info.word_count,
        "updated_at": info.updated_at,
    }, ensure_ascii=False, indent=2)


# ── Tool: session_create ───────────────────────────────────────────────────
@mcp.tool()
def session_create(name: str) -> str:
    """创建新会话。

    Args:
        name: 会话名称
    """
    from src.session import create_session
    info = create_session(name)
    return json.dumps({
        "session_id": info.session_id,
        "name": info.name,
    }, ensure_ascii=False, indent=2)


# ── Tool: session_list ─────────────────────────────────────────────────────
@mcp.tool()
def session_list() -> str:
    """列出所有会话。"""
    from src.session import list_sessions
    sessions = list_sessions()
    return json.dumps({
        "sessions": [
            {"session_id": s.session_id, "name": s.name, "turn_count": s.turn_count, "updated_at": s.updated_at}
            for s in sessions
        ],
        "count": len(sessions),
    }, ensure_ascii=False, indent=2)


# ── Tool: session_read ─────────────────────────────────────────────────────
@mcp.tool()
def session_read(session_id: str) -> str:
    """读取会话详情，包含所有对话轮次。

    Args:
        session_id: 会话 ID
    """
    from src.session import load_session
    data = load_session(session_id)
    if data is None:
        return json.dumps({"error": f"会话不存在: {session_id}"})
    return json.dumps(data, ensure_ascii=False, indent=2)


# ── 入口 ───────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    mcp.run(transport="stdio")
