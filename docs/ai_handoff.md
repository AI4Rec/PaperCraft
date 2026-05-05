# AI 交接文档

本文档服务于后续 agent 快速接手当前 PaperCraft。

## 一句话定位

PaperCraft 当前是一个面向论文写作的本机工作台：

- 单一持久化 Markdown 草稿
- 持久化 Claude Code 终端
- 本机 RAG 内核，经 MCP / Skills 供外层 agent 调用

不再把内层 agent、HTTP query API、仓库内答案生成链路视为正式架构。

## 当前产品边界

外层 agent 负责：

- 理解写作任务
- 读取草稿上下文
- 选择检索策略
- 组织证据
- 辅助写作

仓库内负责：

- workspace / draft / session / evidence 持久化
- `md/tex` 结构化入库
- hybrid retrieval + rerank
- evidence card / bundle 构建
- Web 工作台
- Claude Code 终端托管
- MCP tool surface

## 当前正式入口

- `python -m src.mcp_server`
- `python -m src.cli`
- `uvicorn web.main:app`

其中：

- MCP 是正式智能入口
- CLI 是维护入口
- Web 是草稿与终端壳，不再是 query/agent API 前端

## 关键目录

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

## 工作区模型

当前统一使用：

```text
<workspace>/.papercraft/
```

核心数据：

- `database/structures`
- `database/chunks`
- `database/index`
- `drafts`
- `evidence`
- `sessions`
- `settings`
- `draft_evidence_links.json`
- `workspace.json`

## 已明确降级的旧架构

以下路径属于迁移清理对象，不应继续作为正式能力扩展：

- `src/agent/*`
- `src/generator/*`
- 历史 query / planner / answer synthesis 主链路（已删除）
- 历史 HTTP query / agent router（已删除）

发布版仓库已经剔除了大部分历史 query / agent / generator 主链路；如需参考历史实现，应回到原始开发仓库查看。

## 当前优先级

1. 收口正式入口，彻底退出 query/agent API 心智
2. 保持 `mcp_server` 的纯检索闭环稳定
3. 统一 `.papercraft` 工作区命名
4. 逐步清理旧 agent / generator / query 主链路

## 交接判断标准

如果一个模块在帮助“Claude Code 使用本机 RAG 和草稿工作”，倾向保留。

如果一个模块在试图“自己充当内层 agent 或答案生成器”，倾向删除。
