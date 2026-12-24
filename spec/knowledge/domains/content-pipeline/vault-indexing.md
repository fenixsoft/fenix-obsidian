# Vault 索引

<!-- knowledge: capability=vault-indexing rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

SQLite 单文件索引：docs / passages / links 与三路检索表（jieba 词法、trigram、向量）落在一块随盘走的 `fob.sqlite` 里，靠增量同步与 vault 保持一致。

## 规则

- 索引存于 `<盘>/fenix-obsidian/index/fob.sqlite`，至少含表：`docs`（`relpath` UNIQUE、`ext`、`title`、`mtime`、`size`、`sha256`、`status`、`props` JSON、`n_passages`、`indexed_at`、`error`）、`passages`、`links`、`meta`，以及虚拟表 `fts_lex`、`fts_tri` 与向量表 `vecs`。
- 所有路径一律为 vault 相对路径（统一 `/` 分隔），不存绝对路径——盘目录整体复制到别的路径后无需重建即可检索。
- 增量同步以 `relpath + mtime + size` 判断变化，变化后重算 `sha256`，仅内容确实变化的文件重新抽取；已删除文件从 `docs`、`passages`、`links`、`fts_lex`、`fts_tri`、`vecs` 全部移除；未变化文件跳过（`indexed_at` 不变）。
- 扫描跳过 `.obsidian/`、`.trash/`、以 `.` 开头的文件与目录、`index/`、`viewer/`。
- `fts_lex`（jieba 词法）：FTS5 表，列 `title_tokens`、`heading_tokens`、`body_tokens`，内容为 jieba `cut_for_search` 分词后空格连接、ASCII 小写化；查询用同一分词器；排序用 `bm25(fts_lex, 10.0, 4.0, 1.0)`（标题权重最高，正文最低）；查询先全部词元 AND，命中不足 `limit` 时放宽为 OR。两字中文词由本表覆盖。
- `fts_tri`（trigram 子串）：FTS5 `tokenize='trigram'` 表，列 `title`、`body` 原文；覆盖 IP、型号、编号与英文子串。
- 向量为可降级的可选层：启用时用 `BAAI/bge-small-zh-v1.5`（512 维）为每个段落生成向量，float32 blob 存 `vecs`（含 `model` 名），查询用同一模型；模型缺失、下载或加载失败时 `meta.embeddings` 记为 `disabled`，索引与检索继续以纯词法工作；模型加载惰性，未启用向量时不得 import torch / transformers。
- 服务端 watcher：`fob serve` 每 `index.watch_interval_s` 秒（默认 10，去抖）执行一次增量同步，新文件在不超过 2 个轮询周期后可查。
- `fob index --rebuild` 删除并重建所有表与索引。

## 代码锚点

- 主实现：`fob/index/`（`store.py`、`sync.py`、`tokenize.py`、`embeddings.py`、`watcher.py`）
- 单源符号：`fob/index/store.py`（schema、写入与查询）
- 消费方：`fob/search/`（三路检索）、`fob/serve/api.py`（服务端同步入口）
- 守卫测试：`tests/test_store_sync.py`、`tests/test_tokenize.py`、`tests/test_embeddings.py`（嵌入用确定性假嵌入器覆盖向量路径，真实模型测试自动 skip）

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录存储 schema、增量同步、双 FTS 表、可降级向量与 watcher 规则。
