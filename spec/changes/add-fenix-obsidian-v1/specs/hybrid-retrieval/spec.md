## ADDED Requirements

### Requirement: 混合检索管线
`search` MUST 依次执行：① 词法（`fts_lex`，AND→OR 放宽）；② trigram（`fts_tri`，对查询中 ≥3 字符的片段）；③ 向量（仅 `mode` 为 `auto|hybrid` 且向量可用时，对全部向量做余弦取 top 3k）；随后 MUST 用 RRF（k=60）融合、按段落去重，输出 `sources[]` 标明每条命中的来源（`lex|tri|vec` 子集）。`--mode lexical` MUST 跳过向量。

#### Scenario: 多路融合
- **WHEN** 查询 `NAS IP`，库中有标题含 NAS 的 md 与正文含 192.168.1.10 的 pdf
- **THEN** 两篇文档都出现在结果中，pdf 命中的 `sources` 含 `tri`，md 命中的 `sources` 含 `lex`

#### Scenario: 强制词法
- **WHEN** 向量可用但传入 `--mode lexical`
- **THEN** `mode_used` 为 `lexical`，`sources` 不含 `vec`

### Requirement: 过滤与分组
`search` MUST 支持 `--limit N`（默认 10）、`--ext pdf,pptx`、`--path <前缀>`、`--tag <标签>`、`--group-by-doc`（每篇文档最多保留排名最高的若干段，并附 `doc_hit_count`）。

#### Scenario: 按类型过滤
- **WHEN** `--ext pdf`
- **THEN** 所有 hit 的 `ext` 为 `pdf`

### Requirement: 片段与高亮
每个 hit MUST 带 `snippet`：以首个命中词为中心的 ±150 字窗口，总长不超过 400 字，命中词以 `«»` 包裹；另给 `matched_terms[]`。`--full` MUST 附完整段落 `text`。

#### Scenario: 片段窗口
- **WHEN** 段落 1200 字且命中词在第 900 字附近
- **THEN** `snippet` 长度 ≤ 400，含 `«命中词»`，且无 `--full` 时不返回 `text`

### Requirement: 按定位读取原文（`read`）
`read <relpath>` MUST 从**原文件**即时抽取（不依赖索引）并按定位返回：`--page N`（pdf）、`--slide N`（pptx）、`--section "<标题>"`（md/docx/html：返回该标题下全部内容）、`--passage K`（索引中第 K 段）、`--lines a-b`（纯文本）。`--max-chars N` MUST 截断并标记 `truncated: true` 与 `next_locator`。

#### Scenario: 读 PDF 某页
- **WHEN** `fob read 文档.pdf --page 2`
- **THEN** 返回第 2 页文本、`locator: {"page": 2}`、`truncated: false`

#### Scenario: 读 Markdown 小节
- **WHEN** `fob read 笔记.md --section "部署"`
- **THEN** 返回"部署"标题下、下一个同级或更高级标题之前的内容

### Requirement: 页面渲染（`render`）
`render <relpath> --page N --out <png>` MUST 用 PyMuPDF 把 PDF 页渲成 PNG；`--slide N` 对 pptx MUST 在 `soffice` 可用时先转 PDF 再渲染，否则返回 `needs_libreoffice`。

#### Scenario: 渲染 PDF 页
- **WHEN** `fob render 文档.pdf --page 1 --out /tmp/p1.png`
- **THEN** 生成合法 PNG（文件头 `89 50 4E 47`），宽 ≥ 1000 像素

### Requirement: 列表、标签、链接
`list` MUST 支持 `--ext`、`--path`、`--tag`、`--limit`、`--sort mtime|title`；`tags` MUST 统计 frontmatter `tags` 与正文 `#标签`；`links <笔记>` 与 `backlinks <笔记>` MUST 基于 md 中解析出的 wikilink。

#### Scenario: 反向链接
- **WHEN** `A.md` 含 `[[B]]`，执行 `fob backlinks B.md`
- **THEN** 结果含 `A.md`

### Requirement: 查看器深链（`open`）
`open <relpath> [--page N]` MUST 输出 `{"url": ..., "vault_id": ...}`：本地模式为 `http://127.0.0.1:<viewer.port>/vault/<id>/<relpath>`，远端模式为 `<public_url>/vault/<id>/<relpath>`；`<id>` MUST 读取 `<盘>/fenix-obsidian/viewer/registry.json` 中的 vault id。

#### Scenario: 本地深链
- **WHEN** 本地模式下执行 `fob open 40-References/文档.pdf --page 3`
- **THEN** 输出 URL 以 `http://127.0.0.1:27125/vault/` 开头、以 `40-References/文档.pdf` 结尾
