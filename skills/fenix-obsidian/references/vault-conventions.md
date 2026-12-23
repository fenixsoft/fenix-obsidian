# Vault 约定

## 目录（PARA 风格轻量骨架）

| 目录 | 放什么 |
|---|---|
| `00-Inbox/` | 新进来的一切；`fob add` 默认落点，定期整理归位 |
| `10-Notes/` | 常设笔记：人、地点、设备、账号说明 |
| `20-Areas/` | 长期领域：家庭、服务器、财务、健康 |
| `30-Projects/` | 有始有终的项目，每项目一个目录 |
| `40-References/` | 外部资料：PDF/DOCX/PPTX、网页片段、扫描件（可配同名 `.md` 写摘要） |
| `50-Journals/` | 日记/周记（`YYYY/MM/DD.md`） |
| `90-Attachments/` | 图片等附件 |
| `bases/` | Bases 视图：人脉 / 设备 / 项目 / 文档 / 收件箱 |
| `Home.md` | 入口 |

## Frontmatter 字段

必填：`title`（文件名即标题时也建议显式写）。可选：

- `aliases`：别名列表（检索时会命中）
- `tags`：标签列表；正文里也可用 `#标签`
- `source` / `url`：来源
- `date`：日期（`YYYY-MM-DD`）
- `people` / `project` / `device` / `status`：关系字段，Bases 视图按它们过滤

示例：

```yaml
---
title: 家庭 NAS
aliases: [群晖]
tags: [设备, 网络]
device: DS923+
date: 2026-12-23
---
```

## 链接

- 笔记间用 `[[wikilink]]`（可带别名 `[[NAS|家里 NAS]]`、锚点 `[[项目/凤凰架构#部署]]`）。
- `fob links` / `fob backlinks` 基于这些链接给出图谱。
- 文档类文件放 `40-References/<主题>/`，摘要写在同名 `.md` 里并用 frontmatter 关联。

## 存入流程

1. `fob add <文件>` 或 `fob add --text "…" --title "…"`（自动去重、增量索引）。
2. 需要归类时移动到目标目录后再 `fob index`（或等 watcher 自动同步）。
3. 文件名即标题，避免 `新建文档.md` 这类无意义名字。
