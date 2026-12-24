# fob 命令行

<!-- knowledge: capability=fob-cli rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

`fob` CLI 是人与 agent 的统一入口：盘自动发现、本地 / 远端双模式、与模式无关的 JSON 输出契约，以及盘级布局初始化与三级配置。

## 规则

- 盘级布局：`<挂载点>/fenix-obsidian/` 下含 `.fob-disk`（JSON：`schema`、`created`、`vault`）、`fob.yaml`（vault 名与索引设置）、`vaults/<name>/`（从 `vault-template/` 复制骨架）、`index/`（schema 已建的空 `fob.sqlite`）、`viewer/`（供 markport registry 落位）。`fob init --disk <挂载点> --name <vault>` 幂等：已存在的条目一律跳过，绝不覆盖已有资料。
- 本地模式判定顺序：① 配置 `vault.path` 存在且含 `.fob-disk`；② 在 `/mnt/*`、`/media/*/*`、`/run/media/*/*`、`/Volumes/*`、Windows 各盘符根的固定层级下发现 `fenix-obsidian/.fob-disk`。均未命中且配置了 `remote.url + remote.token` 时进入远端模式；两者皆无时退出码 2，输出 `not_configured` 错误。
- 所有数据类命令（search / read / render / list / tags / links / backlinks / open / add / index / status）同时支持本地与远端模式；远端为 HTTPS 薄客户端，JSON 结构与本地完全一致，仅顶层多 `_mode: "remote"`（本地 `"local"`）。`--local` / `--remote` 可强制模式。
- 退出码约定：0 成功、1 执行错误、2 不可用 / 未配置。错误一律为 `{"error": {"code", "message", "hint"}}`。默认输出 JSON，`--text` 输出人类可读表格。
- `fob status` 报告：`mode`、盘挂载状态（`disk: ok|missing`）、`root`、vault 名、`pending_changes`、远端可达性（`ok|unreachable|pin_mismatch|unauthorized`）、`embeddings: enabled|disabled`；服务器模式另报三个服务端口监听状态。任何一项异常都不得让命令崩溃。远端证书指纹与 `remote.pin` 不一致时不发送 token。
- 三级配置：机器级 `~/.config/fenix-obsidian/config.yaml`（`vault.path`、`remote.url/token/pin`、`mode`，权限 0600）；盘级 `<盘>/fenix-obsidian/fob.yaml`（`vault`、`index.*`）；服务器级 `~/.config/fenix-obsidian/server.yaml`（API / 网关 / 查看器 host 与 port、`tls.cert/key`、`public_url`、`viewer.writable`、`backup.*`、`state_db`、`index.watch_interval_s`）。`fob config set remote --url --token [--pin]` 一条命令写入三项；`fob config show` 对 token 掩码。
- Vault 模板：`vault-template/` 含目录 `00-Inbox`、`10-Notes`、`20-Areas`、`30-Projects`、`40-References`、`50-Journals`、`90-Attachments`、`bases/`（`人脉.base`、`设备.base`、`项目.base`、`文档.base`、`收件箱.base`）、`Home.md`、`.obsidian/` 配置；不含任何个人信息或文档二进制。
- 本地搜索前的有界增量同步：变化文件数 ≤ 200 则先同步再返回结果；超过则不同步，输出 `needs_index` 错误并提示 `fob index`，退出码 1。`--no-sync` 跳过同步。

## 代码锚点

- 主实现：`fob/cli.py`（命令面）、`fob/init.py`（盘初始化）、`fob/config.py`（三级配置）、`fob/paths.py`（盘发现与路径判定）
- 单源符号：`fob/paths.py`（盘标记发现与本地 / 远端模式判定）
- 消费方：`bin/fob` 启动器（软链到 `~/.local/bin/fob`）；`skills/fenix-obsidian/SKILL.md` 引导 agent 调用
- 守卫测试：`tests/test_cli.py`、`tests/test_config.py`、`tests/test_init.py`、`tests/test_paths.py`；模板完整性见 `tests/test_install_static.py`
- 配套资产：`vault-template/`、`config/machine.yaml.template`

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录盘布局与初始化、模式判定、输出契约、三级配置与 vault 模板规则。
