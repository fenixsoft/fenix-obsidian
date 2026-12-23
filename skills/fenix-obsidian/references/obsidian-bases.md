# Obsidian Bases 视图精要

Bases 是 Obsidian 1.9+ 的属性驱动表格视图，文件为 `.base`（YAML）。vault 模板自带
5 个视图：`人脉.base`、`设备.base`、`项目.base`、`文档.base`、`收件箱.base`。

## 结构

```yaml
filters:
  and:
    - file.hasProperty("people")      # 有 people 属性的笔记
    - file.inFolder("10-Notes")       # 位于某目录
views:
  - type: table
    name: 人脉
    order:                             # 列
      - file.name
      - people
      - project
```

## 常用过滤器函数

| 函数 | 含义 |
|---|---|
| `file.hasProperty("x")` | 有属性 x |
| `file.inFolder("dir")` | 在目录下（含子目录） |
| `file.name == "x"` | 文件名精确 |
| `x prop == value`、`prop != value` | 属性比较 |
| `or:` / `and:` / `not:` | 组合逻辑（列表形式） |

## 常用列

`file.name`（文件名）、`file.mtime`（修改时间）、`file.folder`（目录），以及任意
frontmatter 属性（`tags`、`people`、`device`、`status`、`date`…）。

## 与 fob 的关系

- Bases 是**人工浏览**入口（桌面 App / 网页查看器里看）。
- agent 检索一律走 `fob search --tag/--path/--ext`；两者按同一套 frontmatter 属性对齐。
- 新建视图：在 `bases/` 目录加 `<名字>.base`，Home.md 里用 `![[名字.base]]` 嵌入。
