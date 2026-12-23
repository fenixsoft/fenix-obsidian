## ADDED Requirements

### Requirement: markport 安装脚本
`viewer/setup.sh` MUST：① 以固定 commit 克隆 `https://github.com/MusiCode1/markport` 到 `vendor/markport`（已在则 `checkout` 到该 commit）；② 执行其 `scripts/update-obsidian-mobile.js --version 1.12.7` 与 `scripts/patch-obsidian-mobile.js` 下载并处理 Obsidian bundle；③ 在 `src/runtime-server/server` 执行 `npm install --omit=dev`。脚本 MUST 幂等，`vendor/` MUST 被 git 忽略，仓库中 MUST NOT 包含 markport 代码或 Obsidian bundle。

#### Scenario: 安装落位
- **WHEN** 在有网络与 Node ≥ 18 的环境执行 `bash viewer/setup.sh`
- **THEN** `vendor/markport/src/runtime-server/server/node_modules` 与 `vendor/obsidian-mobile` 存在；再次执行退出 0 且不重复下载

### Requirement: 查看器运行配置
查看器 MUST 以环境变量 `PORT=27125`、`HOST=127.0.0.1`、`VAULT_PATH=<盘>/fenix-obsidian/vaults/<name>`、`VAULT_REGISTRY=<盘>/fenix-obsidian/viewer/registry.json`、`WATCH_POLLING=true` 启动；`install.sh --server` MUST 生成该环境文件 `~/.config/fenix-obsidian/viewer.env`。

#### Scenario: 列出 vault
- **WHEN** 查看器启动后 `curl http://127.0.0.1:27125/api/vaults/list`
- **THEN** 返回包含我们 vault 的条目，且其 `id` 在重启后不变

### Requirement: 文档级深链
`GET /vault/<id>/<relpath>` MUST 返回 200 的应用壳，前端据此打开对应笔记（由 markport 提供，本能力只保证 registry 中 `id` 稳定）。

#### Scenario: 深链可达
- **WHEN** `curl -o /dev/null -w '%{http_code}' http://127.0.0.1:27125/vault/<id>/Home.md`
- **THEN** 为 200

### Requirement: systemd 单元
`systemd/fenix-obsidian-viewer.service` MUST 以 `EnvironmentFile=%h/.config/fenix-obsidian/viewer.env`、`WorkingDirectory=<仓库>/vendor/markport/src/runtime-server/server`、`ExecStart=/usr/bin/node index.js` 运行，`Restart=on-failure`，不随盘离线而失败（查看器自身在盘离线时由网关挡住）。

#### Scenario: 单元可校验
- **WHEN** `systemd-analyze verify systemd/fenix-obsidian-viewer.service`
- **THEN** 退出码 0
