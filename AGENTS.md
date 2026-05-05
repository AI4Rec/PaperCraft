# AGENTS.md

面向自动化 agent 的仓库指引。

## 产品边界

PaperCraft 当前是一个论文写作工作台，不是通用 RAG 问答 demo。

正式产品结构：

- 单一持久化 Markdown 草稿
- 持久化 Claude Code 终端
- 本机 RAG 内核，通过 MCP / Skills 提供证据能力

外层 agent 负责：

- 理解写作任务
- 读取草稿上下文
- 决定检索策略
- 组织证据与写作内容

仓库内部负责：

- workspace / draft / session / evidence 持久化
- `md/tex` 结构化入库
- retrieval + rerank
- evidence card / bundle 构建
- Web 工作台与终端壳
- MCP tool surface

以下不再是正式方向：

- 内层 agent loop
- HTTP query / agent API 主链路
- 仓库内 prompt 编排与最终答案生成

## 开发落点

优先修改：

- `src/workspace.py`
- `src/draft.py`
- `src/session.py`
- `src/draft_evidence_links.py`
- `src/mcp_server.py`
- `src/pipeline/ingest_text.py`
- `src/pipeline/ingest_text_all.py`
- `src/ingestion/structured_text_*`
- `src/retrieval/*`
- `src/query/service.py`
- `src/query/retrieval_orchestrator.py`
- `src/evidence_cards.py`
- `src/evidence_card_store.py`
- `web/routers/terminal.py`
- `web/routers/drafts.py`
- `web/routers/evidence.py`
- `web/routers/papers.py`
- `web/routers/sessions.py`
- `web/routers/workspace.py`

默认不要继续扩展：

- `src/agent/*`
- 历史 query / generator 主链路（已删除）
- `web/routers/query.py`
- `web/routers/agent.py`

## 修改原则

- 新功能优先落在 `src/` 正式实现，不堆在 `experiments/`
- 判断模块去留时，只问它是否在“帮助 Claude Code 使用本机 RAG 和草稿工作”
- 如果一个模块在“替仓库内部做推理、规划、答案生成”，默认视为迁移期遗留
- 修改路径、配置或 schema 时，优先保证 `.papercraft` 工作区模型稳定

## 入口

正式入口：

- `python -m src.mcp_server`
- `python -m src.cli`
- `uvicorn web.main:app`

CLI 当前重点命令：

- `workspace`
- `ingest-text`
- `ingest-text-all`
- `draft`
- `session`
- `evidence`

Web 当前重点能力：

- main.md 编辑
- Claude Code 终端
- workspace / papers / evidence / session 浏览
- 入库入口

## 提交倾向

如果改动主要是清理旧架构、统一文档、收口入口，优先使用：

- `refactor:`
- `docs:`
