## ADDED Requirements

### Requirement: 盘级布局与 `fob init`
系统 SHALL 提供 `fob init --disk <挂载点> --name <vault>`，在 `<挂载点>/fenix-obsidian/` 下创建：`.fob-disk`（JSON：`schema`、`created`、`vault`）、`fob.yaml`（vault 名与索引设置）、`vaults/<name>/`（从 `vault-template/` 复制骨架）、`index/`（空 `fob.sqlite`，schema 已建）、`viewer/`（空目录，供 markport registry 落位）。命令 MUST 幂等：已存在的条目一律跳过，绝不覆盖已有资料。

#### Scenario: 在空挂载点上初始化
- **WHEN** 对一个空目录执行 `fob init --disk <dir> --name fenix`
- **THEN** 退出码 0，`<dir>/fenix-obsidian/` 下存在 `.fob-disk`、`fob.yaml`、`vaults/fenix/Home.md`、`index/fob.sqlite`、`viewer/`，且 JSON 输出 `{"ok": true, "root": "<dir>/fenix-obsidian", "vault": "fenix"}`

#### Scenario: 重复初始化不破坏资料
- **WHEN** 已初始化的盘上存在 `vaults/fenix/00-Inbox/笔记.md`，再次执行 `fob init`
- **THEN** 该笔记内容逐字节不变，命令仍退出 0

### Requirement: 跨平台盘自动发现
本地模式判定顺序 MUST 为：① 配置 `vault.path` 存在且含 `.fob-disk`；② 在 `/mnt/*`、`/media/*/*`、`/run/media/*/*`、`/Volumes/*`、Windows 各盘符根下的 `fenix-obsidian/.fob-disk`（扫描深度不超过上述固定层级）发现标记。均未命中且配置了 `remote.url + remote.token` 时进入远端模式；两者皆无时 MUST 退出码 2 并输出 `{"error": {"code": "not_configured", "message": ..., "hint": ...}}`。

#### Scenario: 标记命中进入本地模式
- **WHEN** `/mnt/fakeusb/fenix-obsidian/.fob-disk` 存在（测试中用临时目录模拟挂载点列表），执行 `fob status`
- **THEN** 输出 `mode: "local"` 且 `root` 指向该目录

#### Scenario: 无盘无远端配置时如实报错
- **WHEN** 没有任何标记且未配置远端，执行 `fob search x`
- **THEN** 退出码 2，输出 `not_configured` 错误 JSON，不输出任何搜索结果

### Requirement: 本地 / 远端模式与输出契约
所有数据类命令（search / read / render / list / tags / links / backlinks / open / add / index / status）MUST 同时支持本地与远端模式，远端模式为 HTTPS 薄客户端，输出的 JSON 结构与本地模式完全一致，仅多一个顶层字段 `_mode: "remote"`（本地为 `"local"`）。`--local` / `--remote` MUST 可强制模式。默认输出 JSON 到 stdout；`--text` 输出人类可读表格。退出码约定：0 成功、1 执行错误、2 不可用 / 未配置。错误 MUST 为 `{"error": {"code", "message", "hint"}}`。

#### Scenario: 两种模式输出同构
- **WHEN** 对同一查询分别以本地模式与远端模式（指向本机测试 API）执行 `fob search "NAS"`
- **THEN** 两次输出递归排序后的 JSON 键集合相同（`took_ms`、`open_url` 域名、`_mode` 除外）

#### Scenario: 查询结果结构
- **WHEN** 执行 `fob search "NAS IP" --limit 5`
- **THEN** 输出含 `query`、`mode_used`（`lexical|hybrid`）、`took_ms`、`hits[]`，每个 hit 含 `rank`、`relpath`、`title`、`ext`、`locator`、`snippet`、`score`、`sources[]`、`open_url`

### Requirement: `fob status` / `fob doctor`
`fob status` MUST 报告：`mode`、盘是否挂载（`disk: ok|missing`）、`root`、vault 名、待增量文件数 `pending_changes`、远端可达性（远端模式：`remote: ok|unreachable|pin_mismatch|unauthorized`）、`embeddings: enabled|disabled`。本机服务器模式下还报告三个服务端口是否在监听。任何一项异常都不得让命令崩溃。

#### Scenario: 盘未插入
- **WHEN** 配置了盘路径但目录不存在，执行 `fob status`
- **THEN** 输出 `disk: "missing"`、`mode: "local"`（或回退远端）、`ok: false`，`hint` 给出应插入的位置，退出码 0

#### Scenario: 指纹不匹配
- **WHEN** 远端证书指纹与 `remote.pin` 不一致，执行 `fob --remote status`
- **THEN** 输出 `remote: "pin_mismatch"`，`ok: false`，且不发送 token

### Requirement: 三级配置
配置 MUST 分三级：机器级 `~/.config/fenix-obsidian/config.yaml`（`vault.path`、`remote.url/token/pin`、`mode`，文件权限 0600）；盘级 `<盘>/fenix-obsidian/fob.yaml`（`vault`、`index.*`）；服务器级 `~/.config/fenix-obsidian/server.yaml`（API / 网关 / 查看器 host 与 port、`tls.cert/key`、`public_url`、`viewer.writable`、`backup.*`、`state_db`、`index.watch_interval_s`）。`fob config set remote --url --token [--pin]` MUST 一条命令写入三项，`fob config show` MUST 对 token 做掩码。

#### Scenario: 写入远端配置
- **WHEN** 执行 `fob config set remote --url https://home.icyfenix.cn:27123 --token fob_abc --pin sha256:00`
- **THEN** `config.yaml` 权限为 0600，含三项；`fob config show` 输出中 token 显示为 `fob_…`（不少于 60% 字符被掩码）

### Requirement: Vault 模板
`vault-template/` MUST 包含目录 `00-Inbox`、`10-Notes`、`20-Areas`、`30-Projects`、`40-References`、`50-Journals`、`90-Attachments`、`bases/`（`人脉.base`、`设备.base`、`项目.base`、`文档.base`、`收件箱.base`）、`Home.md`、`.obsidian/`（`app.json`、`appearance.json`、`core-plugins.json`、`community-plugins.json` 为空数组、`types.json`）。模板 MUST NOT 含任何个人信息或文档二进制。

#### Scenario: 模板完整性
- **WHEN** 列出 `vault-template/` 的 git 跟踪文件
- **THEN** 上述目录与文件全部存在，且没有任何 `.pdf/.docx/.pptx/.xlsx/.html` 文件

### Requirement: 本地搜索前的有界增量同步
本地模式下执行 `search` 前 MUST 先做增量同步；若变化文件数 ≤ 200 则同步后立即返回结果，否则 MUST 不同步并输出 `{"error": {"code": "needs_index", "hint": "fob index"}}`，退出码 1。`--no-sync` MUST 跳过同步。

#### Scenario: 少量变化自动同步
- **WHEN** 索引建立后新增 1 个文件，再执行 `fob search "<新文件中的词>"`
- **THEN** 该文件的段落出现在结果中

#### Scenario: 大量变化提示先建索引
- **WHEN** 新增 300 个文件后执行 `fob search x`
- **THEN** 输出 `needs_index` 错误，退出码 1
