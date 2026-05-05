# M1 Workspace And Data Model

本文档记录 PaperCraft 当前采用的工作区与数据模型。

## 目标

M1 的职责不是增强检索，而是给论文写作工作台提供稳定的数据地基：

- 工作区隔离
- 单一草稿持久化
- 证据、会话、设置等状态落盘
- 为外层 Claude Code / Codex 留出稳定工具边界

## 工作区目录

统一采用：

```text
<workspace>/.papercraft/
```

最小结构：

```text
.papercraft/
  database/
    pdf/
    structures/
    chunks/
    index/
  drafts/
  evidence/
  sessions/
  settings/
  draft_evidence_links.json
  workspace.json
```

## 核心原则

- 代码和模型仍在仓库根目录
- 用户项目数据全部落到工作区
- 一个代码仓库可服务多个 workspace
- 草稿、证据、会话必须可被 Web 和持久化终端共同读写

## 当前正式模型

`workspace.json`

- workspace 名称
- workspace 根路径
- app dir 路径
- 默认外层 agent provider
- 创建时间

`drafts/`

- Markdown 草稿正文
- 每篇草稿对应独立元数据

`evidence/`

- evidence bundle 持久化
- 供外层 agent 与前端浏览

`sessions/`

- 会话记录
- 与外层 agent 的长期协作上下文关联

`draft_evidence_links.json`

- 草稿段落到证据卡的关联
- adoption status
- user notes

## 当前状态

M1 已完成并作为当前产品地基持续沿用：

- workspace-aware 配置
- workspace CLI
- Web workspace 状态
- `.papercraft` 路径解析
- draft / session / evidence 基础目录

## 不再使用的旧命名

历史文档中的 `.multirag-doc` 属于旧迁移叙事。

当前产品文档与正式代码一律以 `.papercraft` 为准。
