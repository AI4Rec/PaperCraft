# PaperCraft

PaperCraft 是一个面向论文写作的本机研究工作台。

当前正式产品形态只有三层：

- 单一持久化 Markdown 草稿
- 随 Web 启动的持久化 Claude Code 终端
- 本机部署的 RAG 内核，通过 MCP / Skills 供外层 agent 调用

这意味着 PaperCraft 不再把“内层 agent”“HTTP query API”“仓库内答案生成链路”视为正式架构。外层 `Claude Code / Codex` 负责理解写作任务、读取草稿上下文、决定检索策略和组织写作；仓库内只负责稳定的证据生产与工作区状态管理。

## 当前能力

- 工作区初始化与状态管理
- 单一 Markdown 草稿读写
- 会话、证据包、草稿-证据关联持久化
- `md/tex` 结构化入库
- PDF / multimodal 兼容入库（非主路径）
- 本机混合检索：FTS5 + FAISS + reranker
- 证据卡构建与保存
- Web 端草稿编辑 + 持久化 Claude Code 终端
- MCP Server：向外层 agent 暴露 ingest / retrieve / draft / evidence / session / workspace 能力

## 安装

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

可选：

- 如果需要 PDF / multimodal 兼容路径，建议使用 GPU 环境，并参考 `environment_gpu.yml`
- 如果只使用 `md/tex` 主路径，`requirements.txt` 已覆盖发布版运行所需依赖

## 非目标

以下能力已不再是正式产品方向：

- 仓库内多轮 agent loop
- `standard / decompose / agent` 作为用户可见产品模式
- HTTP `/api/query*` / `/api/agent*` 作为主入口
- 仓库内最终答案生成与 prompt 编排

## 架构

```text
Web UI
  ├── main.md editor
  └── persistent Claude Code terminal
          │
          ├── Skills / MCP
          ▼
    Local RAG Core
      ├── structured ingest for md/tex
      ├── retrieval + rerank
      ├── evidence cards / bundles
      └── workspace / draft / session persistence
```

## 目录

```text
src/
  workspace.py              工作区与目录模型
  draft.py                  单一草稿/草稿元数据管理
  session.py                会话持久化
  draft_evidence_links.py   草稿段落与证据关联
  mcp_server.py             MCP server 入口
  config.py                 配置与路径解析
  ingestion/
    structured_text_*       md/tex 结构化解析与切分
  pipeline/
    ingest_text.py          单篇文本入库
    ingest_text_all.py      批量文本入库
  index/
    metadata_store.py       检索元数据
    vector_store.py         FAISS 存储
    fts_index.py            SQLite FTS5
  retrieval/
    text_retriever.py
    fts_retriever.py
    fusion.py
    reranker.py
  query/
    service.py
    retrieval_orchestrator.py
  evidence_cards.py
  evidence_card_store.py

web/
  main.py                   Web 入口
  routers/
    terminal.py             持久化终端
    drafts.py               草稿读写
    papers.py               已索引论文
    evidence.py             证据包浏览
    sessions.py             会话浏览
    workspace.py            工作区状态
    ingest.py               文本主路径 + PDF 兼容入库入口
  static/
    index.html              工作台界面
    app.js                  前端状态与终端交互
```

## 运行

```bash
# 可选：指定工作区根目录
export PAPERCRAFT_WORKSPACE=/path/to/workspace

# MCP server
python -m src.mcp_server

# Web
uvicorn web.main:app --reload --port 8000

# CLI
python -m src.cli workspace init --name Demo
python -m src.cli ingest-text --source path/to/paper.md
python -m src.cli draft create --title "main"
```

## 工作区

工作区数据目录为：

```text
<workspace>/.papercraft/
```

最小结构：

- `database/structures`
- `database/chunks`
- `database/index`
- `drafts`
- `evidence`
- `sessions`
- `settings`
- `draft_evidence_links.json`
- `workspace.json`

## 发布版说明

这个仓库是从开发目录中提取出的可发布版本，只保留当前产品所需的可执行源码、Web 工作台、MCP 入口和最少必要文档。
