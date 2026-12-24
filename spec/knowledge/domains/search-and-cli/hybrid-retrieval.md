# 混合检索与读取

<!-- knowledge: capability=hybrid-retrieval rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

search 的三路混合检索（词法 + trigram + 向量）与 RRF 融合，以及 read / render / list / tags / links / backlinks / open 一族读取命令。

## 规则

- 检索管线依次执行：① 词法（`fts_lex`，AND→OR 放宽）；② trigram（`fts_tri`，对查询中 ≥3 字符的片段）；③ 向量（仅 `mode` 为 `auto|hybrid` 且向量可用时，对全部向量做余弦取 top 3k）。随后以 RRF（k=60）融合、按段落去重，输出 `sources[]` 标明每条命中的来源（`lex|tri|vec` 子集）。`--mode lexical` 跳过向量。
- 过滤与分组：`--limit N`（默认 10）、`--ext pdf,pptx`、`--path <前缀>`、`--tag <标签>`、`--group-by-doc`（每篇文档最多保留排名最高的若干段，并附 `doc_hit_count`）。
- 片段与高亮：每个 hit 带 `snippet`——以首个命中词为中心的 ±150 字窗口，总长不超过 400 字，命中词以 `«»` 包裹；另给 `matched_terms[]`。`--full` 附完整段落 `text`。
- `read <relpath>` 从**原文件**即时抽取（不依赖索引），按定位返回：`--page N`（pdf）、`--slide N`（pptx）、`--section "<标题>"`（md/docx/html，返回该标题至下一个同级或更高级标题之间的全部内容）、`--passage K`（索引中第 K 段）、`--lines a-b`（纯文本）。`--max-chars N` 截断并标记 `truncated: true` 与 `next_locator`。
- `render <relpath> --page N --out <png>` 用 PyMuPDF 把 PDF 页渲成 PNG（宽 ≥1000 像素）；`--slide N` 对 pptx 在 `soffice` 可用时先转 PDF 再渲染，否则返回 `needs_libreoffice`。
- `list` 支持 `--ext`、`--path`、`--tag`、`--limit`、`--sort mtime|title`；`tags` 统计 frontmatter `tags` 与正文 `#标签`；`links` / `backlinks` 基于 md 中解析出的 wikilink。
- `open <relpath> [--page N]` 输出 `{"url", "vault_id"}`：本地模式为 `http://127.0.0.1:<viewer.port>/vault/<id>/<relpath>`，远端模式为 `<public_url>/vault/<id>/<relpath>`；`<id>` 读取 `<盘>/fenix-obsidian/viewer/registry.json` 中的 vault id。
- search 输出含 `query`、`mode_used`（`lexical|hybrid`）、`took_ms`、`hits[]`；每个 hit 含 `rank`、`relpath`、`title`、`ext`、`locator`、`snippet`、`score`、`sources[]`、`open_url`。

## 代码锚点

- 主实现：`fob/search/`（`pipeline.py`、`lexical.py`、`fuse.py`、`dense.py`、`snippets.py`）、`fob/read.py`
- 单源符号：`fob/search/pipeline.py`（三路召回与 RRF 融合编排）
- 消费方：`fob/cli.py`（本地模式）、`fob/serve/api.py` 与 `fob/serve/remote.py`（远端模式）
- 守卫测试：`tests/test_search.py`、`tests/test_read.py`、`tests/test_e2e.py`

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录三路融合管线、片段高亮与读取命令族规则。
