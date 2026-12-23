## ADDED Requirements

### Requirement: 按扩展名注册的抽取器
系统 SHALL 维护按扩展名注册的抽取器表，每个抽取器实现 `can_handle(path)` 与 `extract(path) -> Iterable[Passage]`，`Passage` 含 `text`、`locator`（JSON：`page` / `slide` / `heading_path` / `para` / `frontmatter` 等）、`heading_path`、`flags[]`。已知但暂不支持的类型（图片 / 视频）与未知扩展 MUST 记录为文档状态（`not_implemented` / `unsupported`），MUST NOT 中断整次索引。

#### Scenario: 支持的类型
- **WHEN** 对 `.md`、`.pdf`、`.docx`、`.pptx`、`.html`、`.htm` 文件执行抽取
- **THEN** 各自返回至少一个 Passage，文档状态为 `ok`

#### Scenario: 未知与占位类型
- **WHEN** 索引一个 `.zip` 与一个 `.jpg`
- **THEN** 两者的文档状态分别为 `unsupported` 与 `not_implemented`，其余文件正常索引

### Requirement: Markdown 抽取
`.md` 抽取器 MUST 按标题层级切分段落（`heading_path` 为标题链，如 `["项目","部署"]`），frontmatter 解析为属性（`title`、`aliases`、`tags`、日期与自定义键）并以 `locator: "frontmatter"` 单独成段；MUST 解析 `[[wikilink]]`（含 `|别名` 与 `#标题`）输出链接列表。

#### Scenario: 带属性的笔记
- **WHEN** 抽取一篇含 frontmatter（`title`、`tags: [服务器]`）与两个二级标题的笔记
- **THEN** 产生 1 个 frontmatter 段 + 至少 2 个正文段，正文段 `heading_path` 正确，属性 `tags` 等于 `["服务器"]`

#### Scenario: wikilink 解析
- **WHEN** 正文含 `[[NAS|家里 NAS]]` 与 `[[项目/凤凰架构#部署]]`
- **THEN** 链接列表包含目标 `NAS` 与 `项目/凤凰架构`

### Requirement: PDF 抽取
`.pdf` 抽取器 MUST 用 PyMuPDF 逐页提取文本块，`locator` 为 `{"page": n}`（从 1 起）；对没有文本层的页面 MUST 标记 `flags: ["needs_ocr"]` 且仍产生一个空段落占位。

#### Scenario: 逐页段落
- **WHEN** 抽取测试中动态生成的 3 页 PDF
- **THEN** 返回 3 个段落，`locator.page` 分别为 1、2、3

#### Scenario: 无文本层页面
- **WHEN** 某页只有图片没有文字
- **THEN** 该页段落 `text` 为空且 `flags` 含 `needs_ocr`

### Requirement: DOCX 抽取
`.docx` 抽取器 MUST 提取段落与表格（表格转成以 ` | ` 分隔的行），按段落样式识别标题并构造 `heading_path`。

#### Scenario: 标题与表格
- **WHEN** 抽取测试中动态生成的含 1 个 Heading 1 与 1 个 2×2 表格的 docx
- **THEN** 产生标题段（`heading_path` 含该标题）与含表格四个单元格文本的段落

### Requirement: PPTX 抽取
`.pptx` 抽取器 MUST 按幻灯片提取标题、正文与备注，`locator` 为 `{"slide": n}`（从 1 起）。

#### Scenario: 逐页幻灯片
- **WHEN** 抽取测试中动态生成的 5 页 pptx（第 3 页含备注）
- **THEN** 返回 5 个段落，`locator.slide` 为 1–5，第 3 段文本包含备注内容

### Requirement: HTML 抽取
`.html/.htm` 抽取器 MUST 提取 `<title>` 与去掉 `script/style/nav/footer` 后的可见文本，按 `h1–h6` 切分并构造 `heading_path`。

#### Scenario: 网页片段
- **WHEN** 抽取含 `<title>`、`<script>`、`<h1>`、`<p>` 的 HTML
- **THEN** 段落文本不含 script 内容，`heading_path` 以 `<h1>` 文本开头，`title` 等于 `<title>`

### Requirement: 旧格式 .doc / .ppt 的可选兜底
`.doc/.ppt` 抽取器 MUST 在 `soffice` 可用时先转换为 OOXML 再走对应抽取器；不可用时 MUST 记录文档状态 `needs_libreoffice` 并带明确错误信息，索引继续。

#### Scenario: 未安装 LibreOffice
- **WHEN** 在 PATH 中无 `soffice` 的环境索引一个 `.doc`
- **THEN** 该文档状态为 `needs_libreoffice`，命令整体仍成功

### Requirement: 段落切块
超过 500 字（CJK 计 1）的段落 MUST 切成多块，相邻块重叠 50 字，`locator` 追加 `chunk: "k/n"`；不足 500 字的段落保持一块。

#### Scenario: 长段落切块
- **WHEN** 抽取一个 1200 字的段落
- **THEN** 得到 3 块，第 2 块开头 50 字等于第 1 块结尾 50 字，`locator.chunk` 形如 `1/3`、`2/3`、`3/3`
