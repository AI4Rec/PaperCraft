"""CLI 入口：workspace、ingest、draft、session、evidence。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from src.workspace import (
    LEGACY_WORKSPACE_ENV_VAR,
    WORKSPACE_ENV_VAR,
    init_workspace,
    load_workspace_info,
    set_workspace_env,
    workspace_exists,
)


def cmd_ingest(args: argparse.Namespace) -> None:
    import warnings

    from src.pipeline.ingest import run_ingest

    warnings.warn(
        "PDF ingest 已降级为辅助路径，建议使用 ingest-text 处理 md/tex 文件。",
        DeprecationWarning,
        stacklevel=1,
    )

    paper_id: str = args.paper_id or Path(args.pdf).stem
    run_ingest(
        Path(args.pdf),
        paper_id=paper_id,
        multimodal=getattr(args, "multimodal", False),
        overwrite=getattr(args, "overwrite", False),
        use_caption_model=getattr(args, "caption_model", False),
    )


def cmd_ingest_all(args: argparse.Namespace) -> None:
    import warnings

    from src.pipeline.ingest_all import run_ingest_all

    warnings.warn(
        "PDF 批量入库已降级为辅助路径，建议使用 ingest-text-all 处理 md/tex 文件。",
        DeprecationWarning,
        stacklevel=1,
    )

    pdf_dir = Path(args.pdf_dir)
    if not pdf_dir.is_dir():
        print(f"[error] 目录不存在：{pdf_dir}")
        return

    pdfs = sorted(pdf_dir.glob("*.pdf"))
    if not pdfs:
        print(f"[warn] 未找到任何 PDF：{pdf_dir}")
        return

    print(f"[ingest-all] 发现 {len(pdfs)} 篇论文：")
    for p in pdfs:
        print(f"  {p.stem}")

    if getattr(args, "staged", False):
        from src.pipeline.staged_ingest import run_staged_ingest_all

        force_stages = getattr(args, "force_stage", None) or []
        skip_caption = getattr(args, "skip_caption", False)
        clean_index = getattr(args, "clean_index", False)
        run_staged_ingest_all(
            pdf_paths=pdfs,
            clean=args.clean,
            clean_index=clean_index,
            force_stages=force_stages,
            skip_caption=skip_caption,
        )
        return

    outcome = run_ingest_all(
        pdf_paths=pdfs,
        clean=args.clean,
        multimodal=getattr(args, "multimodal", False),
        use_caption_model=getattr(args, "caption_model", False),
    )

    results = outcome["results"]
    skipped = outcome["skipped"]
    print("\n" + "=" * 60)
    print(f"{'paper_id':<25} {'pages':>6} {'chunks':>7} {'ntotal':>8}")
    print("-" * 60)
    for r in results:
        print(f"{r['paper_id']:<25} {r['pages']:>6} {r['chunks']:>7} {r['ntotal']:>8}")
    print("=" * 60)
    ntotal = results[-1]["ntotal"] if results else 0
    print(f"[done] 入库 {len(results)} 篇，跳过 {len(skipped)} 篇，索引总向量数：{ntotal}")


def cmd_ingest_text(args: argparse.Namespace) -> None:
    from src.pipeline.ingest_text import run_ingest_text

    source_path = Path(args.source)
    paper_id: str = args.paper_id or source_path.stem
    stat = run_ingest_text(source_path, paper_id=paper_id, overwrite=args.overwrite)
    print(
        f"[done] {stat['paper_id']} | sections={stat['sections']} "
        f"units={stat['content_units']} chunks={stat['chunks']} ntotal={stat['ntotal']}"
    )


def cmd_ingest_text_all(args: argparse.Namespace) -> None:
    from src.pipeline.ingest_text_all import run_ingest_text_all

    source_dir = Path(args.source_dir)
    if not source_dir.is_dir():
        print(f"[error] 目录不存在：{source_dir}")
        return
    sources = sorted(
        path for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in {".md", ".tex"}
    )
    if not sources:
        print(f"[warn] 未找到任何 md/tex 文件：{source_dir}")
        return
    print(f"[ingest-text-all] 发现 {len(sources)} 个文本文档：")
    for source in sources:
        print(f"  {source.name}")
    outcome = run_ingest_text_all(sources, clean=args.clean)
    results = outcome["results"]
    skipped = outcome["skipped"]
    print("\n" + "=" * 72)
    print(f"{'paper_id':<28} {'sections':>8} {'units':>7} {'chunks':>7} {'ntotal':>8}")
    print("-" * 72)
    for r in results:
        print(
            f"{r['paper_id']:<28} {r['sections']:>8} {r['content_units']:>7} "
            f"{r['chunks']:>7} {r['ntotal']:>8}"
        )
    print("=" * 72)
    ntotal = results[-1]["ntotal"] if results else 0
    print(f"[done] 入库 {len(results)} 篇，跳过 {len(skipped)} 篇，索引总向量数：{ntotal}")


def cmd_workspace(args: argparse.Namespace) -> None:
    workspace_root = Path(args.workspace or ".").resolve()
    if args.workspace_command == "init":
        info = init_workspace(
            workspace_root,
            name=args.name,
            agent_provider=args.agent_provider,
        )
        print(f"[workspace] initialized: {info.name}")
        print(f"  root: {info.root}")
        print(f"  app_dir: {info.app_dir}")
        print(f"  agent_provider: {info.agent_provider}")
        return

    if args.workspace_command == "status":
        initialized = workspace_exists(workspace_root)
        print(f"[workspace] root: {workspace_root}")
        print(f"[workspace] initialized: {initialized}")
        info = load_workspace_info(workspace_root)
        if info is not None:
            print(f"[workspace] name: {info.name}")
            print(f"[workspace] app_dir: {info.app_dir}")
            print(f"[workspace] agent_provider: {info.agent_provider}")
        return


def cmd_session(args: argparse.Namespace) -> None:
    from src.session import create_session, delete_session, list_sessions, load_session

    sub = args.session_command
    if sub == "list":
        sessions = list_sessions()
        if not sessions:
            print("[session] 无会话")
            return
        print(f"\n{'session_id':<14} {'name':<24} {'provider':<14} {'turns':>6}  {'updated_at'}")
        print("-" * 80)
        for s in sessions:
            print(f"{s.session_id:<14} {s.name:<24} {s.agent_provider:<14} {s.turn_count:>6}  {s.updated_at}")
    elif sub == "create":
        info = create_session(args.name, agent_provider=args.agent_provider)
        print(f"[session] created: {info.session_id}")
        print(f"  name: {info.name}")
        print(f"  agent_provider: {info.agent_provider}")
    elif sub == "show":
        data = load_session(args.session_id)
        if data is None:
            print(f"[error] session not found: {args.session_id}")
            return
        print(f"\n[session] {data['session_id']}")
        print(f"  name: {data['name']}")
        print(f"  agent_provider: {data.get('agent_provider', '')}")
        print(f"  created_at: {data['created_at']}")
        print(f"  updated_at: {data['updated_at']}")
        turns = data.get("turns", [])
        print(f"  turns: {len(turns)}")
        for t in turns:
            q_preview = t["question"][:60].replace("\n", " ")
            print(f"    [{t['turn_id']}] Q: {q_preview}")
    elif sub == "delete":
        ok = delete_session(args.session_id)
        print(f"[session] deleted: {ok}")


def cmd_draft(args: argparse.Namespace) -> None:
    from src.draft import create_draft, delete_draft, list_drafts, load_draft, update_draft

    sub = args.draft_command
    if sub == "list":
        drafts = list_drafts()
        if not drafts:
            print("[draft] 无草稿")
            return
        print(f"\n{'draft_id':<12} {'title':<28} {'words':>6}  {'updated_at'}")
        print("-" * 70)
        for d in drafts:
            print(f"{d.draft_id:<12} {d.title:<28} {d.word_count:>6}  {d.updated_at}")
    elif sub == "create":
        info = create_draft(args.title, content=args.content or "")
        print(f"[draft] created: {info.draft_id}")
        print(f"  title: {info.title}")
        print(f"  path: {info.path}")
    elif sub == "show":
        data = load_draft(args.draft_id)
        if data is None:
            print(f"[error] draft not found: {args.draft_id}")
            return
        info = data["info"]
        print(f"\n[draft] {info.draft_id}")
        print(f"  title: {info.title}")
        print(f"  path: {info.path}")
        print(f"  words: {info.word_count}")
        print(f"  created_at: {info.created_at}")
        print(f"  updated_at: {info.updated_at}")
        print("--- content ---")
        print(data["content"][:500])
        if len(data["content"]) > 500:
            print("...")
    elif sub == "update":
        info = update_draft(args.draft_id, args.content)
        if info is None:
            print(f"[error] draft not found: {args.draft_id}")
            return
        print(f"[draft] updated: {info.draft_id}  words={info.word_count}")
    elif sub == "delete":
        ok = delete_draft(args.draft_id)
        print(f"[draft] deleted: {ok}")


def cmd_evidence(args: argparse.Namespace) -> None:
    from src.evidence_card_store import (
        delete_evidence_bundle,
        list_evidence_bundles,
        load_evidence_bundle,
    )

    sub = args.evidence_command
    if sub == "list":
        bundles = list_evidence_bundles()
        if not bundles:
            print("[evidence] 无证据包")
            return
        print(f"\n{'bundle_id':<48} {'mode':<12} {'cards':>5}  {'question'}")
        print("-" * 100)
        for b in bundles:
            q_preview = b["question"][:30].replace("\n", " ")
            print(f"{b['bundle_id']:<48} {b['mode']:<12} {b['card_count']:>5}  {q_preview}")
    elif sub == "show":
        bundle = load_evidence_bundle(args.bundle_id)
        if bundle is None:
            print(f"[error] bundle not found: {args.bundle_id}")
            return
        print(f"\n[evidence] {bundle['bundle_id']}")
        print(f"  mode: {bundle.get('mode', '')}")
        print(f"  paper_id: {bundle.get('paper_id', '')}")
        print(f"  question: {bundle.get('question', '')}")
        print(f"  cards: {bundle.get('card_count', 0)}")
        print(f"  generated_at: {bundle.get('generated_at', '')}")
        for c in bundle.get("cards", [])[:5]:
            cid = c.get("card_id", "")
            etype = c.get("evidence_type", "")
            preview = (c.get("excerpt") or c.get("raw_text", ""))[:80].replace("\n", " ")
            print(f"    [{cid}] {etype}: {preview}")
        if bundle.get("card_count", 0) > 5:
            print(f"    ... and {bundle['card_count'] - 5} more")
    elif sub == "delete":
        ok = delete_evidence_bundle(args.bundle_id)
        print(f"[evidence] deleted: {ok}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="src.cli",
        description="PaperCraft CLI：工作区、tex/md 入库与草稿/会话/证据管理",
    )
    parser.add_argument(
        "--workspace",
        default=os.environ.get(WORKSPACE_ENV_VAR) or os.environ.get(LEGACY_WORKSPACE_ENV_VAR),
        help=(
            "Workspace root directory. Defaults to PAPERCRAFT_WORKSPACE "
            "(or legacy MULTIRAG_WORKSPACE) or repo root."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_workspace = sub.add_parser("workspace", help="工作区初始化与状态查看")
    sub_workspace = p_workspace.add_subparsers(dest="workspace_command", required=True)
    p_workspace_init = sub_workspace.add_parser("init", help="初始化当前工作区")
    p_workspace_init.add_argument("--name", default="", help="工作区展示名称")
    p_workspace_init.add_argument(
        "--agent-provider",
        default="claude_code",
        choices=["claude_code", "codex"],
        help="默认外部 agent provider",
    )
    sub_workspace.add_parser("status", help="查看当前工作区状态")

    p_ingest = sub.add_parser("ingest", help="[已降级] 解析 PDF 并建立向量索引，推荐使用 ingest-text")
    p_ingest.add_argument("--pdf", required=True, help="PDF 文件路径")
    p_ingest.add_argument("--paper-id", default="", help="论文标识符（默认取文件名）")
    p_ingest.add_argument("--multimodal", action="store_true", help="同时提取图片、表格、公式")
    p_ingest.add_argument("--overwrite", action="store_true", help="覆盖重建索引与 chunks")
    p_ingest.add_argument("--caption-model", action="store_true", help="启用 caption 模型")

    p_ingest_text = sub.add_parser("ingest-text", help="解析 md/tex 并建立向量索引")
    p_ingest_text.add_argument("--source", required=True, help="md 或 tex 文件路径")
    p_ingest_text.add_argument("--paper-id", default="", help="论文标识符（默认取文件名）")
    p_ingest_text.add_argument("--overwrite", action="store_true", help="覆盖重建索引与 chunks")

    p_ingest_all = sub.add_parser("ingest-all", help="[已降级] 批量入库一个目录下所有 PDF，推荐使用 ingest-text-all")
    p_ingest_all.add_argument("--pdf-dir", required=True, help="PDF 所在目录")
    p_ingest_all.add_argument("--clean", action="store_true", help="从头重建索引")
    p_ingest_all.add_argument("--multimodal", action="store_true", help="同时提取图片、表格、公式")
    p_ingest_all.add_argument("--caption-model", action="store_true", help="启用 caption 模型")
    p_ingest_all.add_argument("--staged", action="store_true", help="启用分阶段 pipeline")
    p_ingest_all.add_argument("--force-stage", type=int, action="append", help="强制重跑指定阶段（可多选）")
    p_ingest_all.add_argument("--clean-index", action="store_true", help="仅清空 index/chunks")
    p_ingest_all.add_argument("--skip-caption", action="store_true", help="跳过 caption 生成")

    p_ingest_text_all = sub.add_parser("ingest-text-all", help="批量入库目录下所有 md/tex")
    p_ingest_text_all.add_argument("--source-dir", required=True, help="md/tex 所在目录")
    p_ingest_text_all.add_argument("--clean", action="store_true", help="从头重建索引")

    p_session = sub.add_parser("session", help="会话管理")
    sub_session = p_session.add_subparsers(dest="session_command", required=True)
    sub_session.add_parser("list", help="列出所有会话")
    p_session_create = sub_session.add_parser("create", help="创建新会话")
    p_session_create.add_argument("--name", required=True, help="会话名称")
    p_session_create.add_argument(
        "--agent-provider",
        default="claude_code",
        choices=["claude_code", "codex"],
        help="会话提供方",
    )
    p_session_show = sub_session.add_parser("show", help="查看会话详情")
    p_session_show.add_argument("session_id", help="会话 ID")
    p_session_del = sub_session.add_parser("delete", help="删除会话")
    p_session_del.add_argument("session_id", help="会话 ID")

    p_draft = sub.add_parser("draft", help="草稿管理")
    sub_draft = p_draft.add_subparsers(dest="draft_command", required=True)
    sub_draft.add_parser("list", help="列出所有草稿")
    p_draft_create = sub_draft.add_parser("create", help="创建新草稿")
    p_draft_create.add_argument("--title", required=True, help="草稿标题")
    p_draft_create.add_argument("--content", default="", help="初始内容")
    p_draft_show = sub_draft.add_parser("show", help="查看草稿内容")
    p_draft_show.add_argument("draft_id", help="草稿 ID")
    p_draft_update = sub_draft.add_parser("update", help="更新草稿内容")
    p_draft_update.add_argument("draft_id", help="草稿 ID")
    p_draft_update.add_argument("--content", required=True, help="新内容")
    p_draft_del = sub_draft.add_parser("delete", help="删除草稿")
    p_draft_del.add_argument("draft_id", help="草稿 ID")

    p_evidence = sub.add_parser("evidence", help="证据包管理")
    sub_evidence = p_evidence.add_subparsers(dest="evidence_command", required=True)
    sub_evidence.add_parser("list", help="列出所有证据包")
    p_ev_show = sub_evidence.add_parser("show", help="查看证据包详情")
    p_ev_show.add_argument("bundle_id", help="Bundle ID")
    p_ev_del = sub_evidence.add_parser("delete", help="删除证据包")
    p_ev_del.add_argument("bundle_id", help="Bundle ID")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.workspace:
        set_workspace_env(args.workspace)

    if args.command == "workspace":
        cmd_workspace(args)
    elif args.command == "ingest":
        cmd_ingest(args)
    elif args.command == "ingest-text":
        cmd_ingest_text(args)
    elif args.command == "ingest-all":
        cmd_ingest_all(args)
    elif args.command == "ingest-text-all":
        cmd_ingest_text_all(args)
    elif args.command == "session":
        cmd_session(args)
    elif args.command == "draft":
        cmd_draft(args)
    elif args.command == "evidence":
        cmd_evidence(args)


if __name__ == "__main__":
    main()
