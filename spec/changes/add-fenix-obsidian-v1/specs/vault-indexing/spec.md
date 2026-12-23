## ADDED Requirements

### Requirement: SQLite 索引存储
索引 MUST 存于 `<盘>/fenix-obsidian/index/fob.sqlite`，至少含表：`docs`（`relpath` UNIQUE、`ext`、`title`、`mtime`、`size`、`sha256`、`status`、`props` JSON、`n_passages`、`indexed_at`、`error`）、`passages`（`pid`、`doc_id`、`ord`、`locator` JSON、`heading_path`、`text`、`ntokens`）、`links`（`src_relpath`、`target`）、`meta`（键值），以及虚拟表 `fts_lex`、`fts_tri` 与向量表 `vecs`。所有路径 MUST 为 vault 相对路径（统一 `/` 分隔），MUST NOT 存绝对路径。

#### Scenario: 建库
- **WHEN** 对一个含 md / pdf / docx / pptx / html 各一份的 vault 执行 `fob index`
- **THEN** 上述表全部存在，`docs` 有 5 行，`passages` 非空，且任意表中找不到以 `/` 开头的路径字符串

#### Scenario: 索引可移植
- **WHEN** 把盘目录整体复制到另一路径后在该路径执行 `fob search`
- **THEN** 无需重建即可命中（`relpath` 相对，不含旧路径）

### Requirement: 增量同步
同步 MUST 以 `relpath + mtime + size` 判断变化，变化后重算 `sha256`，仅内容确实变化的文件重新抽取；已删除的文件 MUST 从 `docs`、`passages`、`links`、`fts_lex`、`fts_tri`、`vecs` 中移除；未变化文件 MUST 跳过（`indexed_at` 不变）。

#### Scenario: 单文件修改
- **WHEN** 修改 1 个文件后执行 `fob index`
- **THEN** 仅该文档的 `indexed_at` 改变，其余文档 `indexed_at` 不变

#### Scenario: 删除文件
- **WHEN** 删除 1 个已索引文件后执行 `fob index`
- **THEN** 所有表中不再有该 `relpath` 的记录，`fob search` 查不到其内容

### Requirement: 扫描跳过清单
扫描 MUST 跳过 `.obsidian/`、`.trash/`、以 `.` 开头的文件与目录、`index/`、`viewer/`。

#### Scenario: 隐藏目录不索引
- **WHEN** vault 的 `.obsidian/app.json` 存在
- **THEN** `docs` 中没有它

### Requirement: jieba 词法索引（`fts_lex`）
`fts_lex` MUST 为 FTS5 表，列 `title_tokens`、`heading_tokens`、`body_tokens`，内容为 jieba `cut_for_search` 分词后以空格连接、ASCII 小写化的结果；查询 MUST 用同一分词器；排序 MUST 使用 `bm25(fts_lex, 10.0, 4.0, 1.0)`。查询 MUST 先以全部词元的 AND 匹配，命中不足（少于 `limit`）时放宽为 OR。

#### Scenario: 两字中文词命中
- **WHEN** 查询 `账号`，库中段落含"管理员账号"
- **THEN** 该段落被命中（trigram 做不到的两字词由本表覆盖）

#### Scenario: 标题权重高于正文
- **WHEN** 文档 A 的标题含"NAS"、文档 B 仅正文含"NAS"
- **THEN** A 的段落排名在 B 之前

### Requirement: trigram 子串索引（`fts_tri`）
`fts_tri` MUST 为 FTS5 `tokenize='trigram'` 表，列为 `title`、`body` 原文；用于 IP、型号、编号与英文子串。

#### Scenario: IP 与型号子串
- **WHEN** 查询 `192.168.1.10` 或 `4090`（库中为 `RTX4090`）
- **THEN** 对应段落被命中且 `sources` 含 `tri`

### Requirement: 可降级的本地向量
启用时 MUST 用 `BAAI/bge-small-zh-v1.5`（512 维）为每个段落生成向量，以 float32 blob 存入 `vecs`（含 `model` 名）；查询 MUST 用同一模型编码。模型缺失、下载失败或加载失败时 MUST 将 `meta.embeddings` 记为 `disabled`，索引与检索 MUST 继续以纯词法工作。模型加载 MUST 是惰性的，未启用向量时不得 import torch / transformers。

#### Scenario: 模型不可用时降级
- **WHEN** 在 `FENIX_OBSIDIAN_EMBED_MODEL=none`（或模型路径不存在）下建索引并搜索
- **THEN** `fob index` 成功、`fob search` 返回 `mode_used: "lexical"`，进程未导入 torch

#### Scenario: 模型可用时写入向量
- **WHEN** 用测试用假嵌入器（确定性哈希向量）建索引
- **THEN** `vecs` 行数等于 `passages` 行数，`meta.embeddings` 为模型名，搜索返回 `mode_used: "hybrid"`

### Requirement: 服务端 watcher
`fob serve` MUST 每 `index.watch_interval_s` 秒（默认 10，去抖）执行一次增量同步，无需人工触发。

#### Scenario: 新文件自动可查
- **WHEN** 服务运行中向 vault 新增一个含关键词的文件
- **THEN** 不超过 2 个轮询周期后 `fob search` 能命中该文件

### Requirement: 全量重建
`fob index --rebuild` MUST 删除并重建所有表与索引。

#### Scenario: 重建后计数一致
- **WHEN** 对已建索引的 vault 执行 `--rebuild`
- **THEN** `docs` 与 `passages` 行数与重建前相同
