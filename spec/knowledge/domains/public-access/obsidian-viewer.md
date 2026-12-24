# Obsidian 网页查看器

<!-- knowledge: capability=obsidian-viewer rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

markport 网页查看器（`127.0.0.1:27125`）：浏览器里跑真正的 Obsidian，登录后可编辑；由安装脚本落位固定 commit，自身无鉴权、靠网关前置。

## 规则

- `viewer/setup.sh` 安装三步：① 以固定 commit 克隆 `https://github.com/MusiCode1/markport` 到 `vendor/markport`（已存在则 `checkout` 到该 commit）；② 执行其 `scripts/update-obsidian-mobile.js --version 1.12.7` 与 `scripts/patch-obsidian-mobile.js` 下载并处理 Obsidian bundle；③ 在 `src/runtime-server/server` 执行 `npm install --omit=dev`。脚本幂等（重复执行不重复下载），`vendor/` 被 git 忽略，仓库中不含 markport 代码或 Obsidian bundle。
- 运行配置：环境变量 `PORT=27125`、`HOST=127.0.0.1`、`VAULT_PATH=<盘>/fenix-obsidian/vaults/<name>`、`VAULT_REGISTRY=<盘>/fenix-obsidian/viewer/registry.json`、`WATCH_POLLING=true`（适配 NTFS）；`install.sh --server` 生成 `~/.config/fenix-obsidian/viewer.env`。`VAULT_REGISTRY` 放盘上保证 vault id 跨重启稳定。
- 文档级深链：`GET /vault/<id>/<relpath>` 返回 200 的应用壳，前端据此打开对应笔记（深链由 markport 提供，本能力只保证 registry 中 `id` 稳定）。
- systemd 单元 `systemd/fenix-obsidian-viewer.service`：`EnvironmentFile=%h/.config/fenix-obsidian/viewer.env`、`WorkingDirectory=<仓库>/vendor/markport/src/runtime-server/server`、`ExecStart=/usr/bin/node index.js`、`Restart=on-failure`；不随盘离线而失败（查看器自身的离线由网关挡住）。
- markport 无鉴权，只绑 loopback；公网可达性完全由网关会话层提供，写操作受网关 `viewer.writable` 写策略约束。

## 代码锚点

- 主实现：`viewer/setup.sh`（固定 commit 安装）；`viewer/SETUP.md` 为说明
- 单源符号：`viewer/setup.sh`（markport 版本锚定的唯一入口）
- 消费方：`systemd/fenix-obsidian-viewer.service`、`server/gateway.mjs`（上游 `127.0.0.1:27125`）、`fob` `open` 命令（产出深链）
- 守卫测试：`tests/test_viewer_setup_static.py`（脚本静态校验：固定 commit、幂等、`vendor/` 忽略）

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录安装脚本、运行配置、深链与 systemd 单元规则。
