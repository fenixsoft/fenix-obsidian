# ADR-002：SQLite 内嵌三路检索栈（FTS5 双表 + jieba + 可降级向量）

date: 2026-12-24
status: accepted

## Context

个人资料库的查询画像：中文两字词（"账号"）、IP / 型号码（`192.168.1.10`、`RTX4090`）与自然语言语义都要命中。实测 SQLite 3.37 的 trigram 对 2 字中文无效；Whoosh / Tantivy / Meilisearch 引入额外依赖或服务，可移植性差；个人库规模（数千–数万段落）用不上专用向量库（sqlite-vec / Chroma / Qdrant）。

## Decision

检索全部内嵌在随盘走的单个 SQLite 文件里，三路召回 + RRF 融合：

- `fts_lex`：FTS5 表，jieba `cut_for_search` 预分词（空格连接、ASCII 小写化），`bm25(10, 4, 1)` 列权重，覆盖中文词级 BM25；查询用同一分词器，先 AND 后放宽 OR。
- `fts_tri`：FTS5 trigram 表存原文，覆盖 IP / 型号 / 英文子串。
- 向量为可选层：bge-small-zh-v1.5 以 float32 blob 存 `vecs`，numpy 暴力余弦；模型缺失即 `meta.embeddings=disabled`，自动降级纯词法，模型加载惰性。
- 融合用 RRF（k=60）：免调三路分数量纲，`sources[]` 保留来源便于调试。

## Consequences

- 索引随盘可移植，Windows / Linux 通用，无任何外部服务依赖。
- 中文词、子串、语义三类查询各有覆盖；向量可用性与否只影响召回宽度，不影响可用性。
- 排序质量受 RRF 固定权重约束，后续若要精调需引入融合权重或重排层——属新决策。
- jieba 首次加载约 1 s：服务端启动预热，CLI 本地模式接受。
