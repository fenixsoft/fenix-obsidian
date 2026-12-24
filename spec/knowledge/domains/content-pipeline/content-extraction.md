# 内容抽取

<!-- knowledge: capability=content-extraction rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

把 md / pdf / docx / pptx / html 等异构文件抽成带定位信息的段落（Passage），是索引与按定位读取共用的单源抽取层。

## 规则

- 抽取器按扩展名注册，每个实现 `can_handle(path)` 与 `extract(path) -> Iterable[Passage]`；`Passage` 含 `text`、`locator`（JSON：`page` / `slide` / `heading_path` / `para` / `frontmatter` 等）、`heading_path`、`flags[]`。
- 支持的类型为 `.md`、`.pdf`、`.docx`、`.pptx`、`.html` / `.htm`。图片 / 视频记录文档状态 `not_implemented`，未知扩展记录 `unsupported`，两者都不中断整次索引。
- Markdown：按标题层级切分段落，`heading_path` 为标题链（如 `["项目","部署"]`）；frontmatter 解析为属性（`title`、`aliases`、`tags`、日期与自定义键）并以 `locator: "frontmatter"` 单独成段；解析 `[[wikilink]]`（含 `|别名` 与 `#标题`）输出链接列表。
- PDF：PyMuPDF 逐页提取文本块，`locator` 为 `{"page": n}`（从 1 起）；无文本层的页面标记 `flags: ["needs_ocr"]` 并仍产生一个空段落占位。
- DOCX：提取段落与表格，表格转成以 ` | ` 分隔的行；按段落样式识别标题并构造 `heading_path`。
- PPTX：按幻灯片提取标题、正文与备注，`locator` 为 `{"slide": n}`（从 1 起）。
- HTML：提取 `<title>` 与去掉 `script/style/nav/footer` 后的可见文本，按 `h1–h6` 切分并构造 `heading_path`。
- 旧格式 `.doc` / `.ppt`：`soffice` 可用时先转换为 OOXML 再走对应抽取器；不可用时记录文档状态 `needs_libreoffice` 并带明确错误信息，索引继续。
- 段落切块：超过 500 字（CJK 计 1）的段落切成多块，相邻块重叠 50 字，`locator` 追加 `chunk: "k/n"`；不足 500 字保持一块。

## 代码锚点

- 主实现：`fob/extract/`（`base.py` 注册表、`markdown.py`、`pdf.py`、`docx.py`、`pptx.py`、`html.py`、`legacy.py`、`chunker.py`）
- 单源符号：`fob/extract/base.py`（抽取器注册表与 Passage 契约）
- 消费方：`fob/index/sync.py`（索引进料）、`fob/read.py`（`read` 按定位即时抽取）
- 守卫测试：`tests/test_extract_md.py`、`tests/test_extract_pdf.py`、`tests/test_extract_docx.py`、`tests/test_extract_pptx.py`、`tests/test_extract_html.py`、`tests/test_extract_registry.py`、`tests/test_chunker.py`；测试 fixtures 由 `tests/fixtures/make_fixtures.py` 运行时动态生成，仓库零二进制

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录五类抽取器、旧格式兜底与段落切块规则。
