# Obsidian 风格 Markdown 精要

## 基础

- 标题：`#`–`######`；`fob` 按 1–6 级标题切分段落，标题链用于 `--section` 定位。
- 强调：`**粗体**`、`*斜体*`、`==高亮==`、`~~删除线~~`。
- 列表：`-` / `1.`；任务：`- [ ]` / `- [x]`。
- 代码：行内 `` `code` ``；围栏 ``` ```python ``。

## Obsidian 特有

- Wikilink：`[[目标]]`、`[[目标|别名]]`、`[[目标#标题]]`；嵌入：`![[图片.png]]`。
- 标签：正文任意位置 `#标签`（可层级 `#项目/凤凰架构`）；frontmatter `tags:` 列表更规范。
- Callout：

  ```markdown
  > [!note] 标题
  > 内容
  ```

  类型：`note` / `info` / `tip` / `warning` / `danger`。
- 注释：`%%这是预览里不可见的注释%%`。
- 属性（frontmatter）：文件开头的 YAML 块，字段见 vault-conventions。

## 数学与图表

- 行内公式 `$E=mc^2$`；块级 `$$…$$`。
- Mermaid 图表用 ```mermaid 围栏。

## 建议的笔记骨架

```markdown
---
title: <标题>
tags: []
date: YYYY-MM-DD
---

# <标题>

<一段话结论>

## 背景
## 事实
- 结论一（出处）
## 相关
- [[相关笔记]]
```

写完存库：`fob add --text "<全文>" --title "<标题>"` 或把文件放进盘上目录后 `fob index`。
