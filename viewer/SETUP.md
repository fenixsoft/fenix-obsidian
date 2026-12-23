# 查看器安装与升级（markport）

## 现状与固定点

| 项 | 值 |
|---|---|
| 上游仓库 | <https://github.com/MusiCode1/markport> |
| 固定 commit | `e321e7c6b7d693a4c56ae9cf2054cf8e61188988`（2026-09-26） |
| Obsidian bundle | `1.12.7`（移动端 bundle，由脚本从官方下载） |
| 落位 | `vendor/markport/`、Obsidian bundle（`vendor/markport/vendor/obsidian-mobile/`，经 `vendor/obsidian-mobile` 符号链接暴露到仓库根）、`src/runtime-server/server/node_modules/` |
| 入库 | 均不入库：`/vendor/` 已被 .gitignore 排除，仓库内不存在任何 markport 代码或 bundle |

安装：`bash viewer/setup.sh`（幂等，重复执行只补缺失部分）。
网络受限时：`HTTPS_PROXY=http://127.0.0.1:20122 bash viewer/setup.sh`。

## 为什么固定 commit

markport 项目年轻（v0.2.0 时期），路由、配置项与 bundle 处理脚本都可能变化。
固定 commit 保证「安装结果可复现、升级是显式动作」，与 `fob open` 依赖的
`/vault/<id>/<path>` 深链格式解耦——升级前先确认深链路由未变。

## 升级步骤

1. 看上游变更：<https://github.com/MusiCode1/markport/compare/e321e7c...main>，
   重点确认：
   - `src/runtime-server/server` 的启动入口与环境变量（`PORT` / `HOST` / `VAULT_PATH` / `VAULT_REGISTRY` / `WATCH_POLLING`）；
   - `/vault/<id>/<path>` 深链路由仍然存在；
   - `/api/fs/*` 与 `/api/vaults/*` 的读写路径（网关写策略按这些前缀拦截）。
2. 修改 `viewer/setup.sh` 顶部的 `MARKPORT_COMMIT` 为目标 commit（如需换 Obsidian 版本，同步改 `OBSIDIAN_VERSION`）。
3. 重跑 `bash viewer/setup.sh`（脚本会 fetch + checkout 到新 commit，bundle 按新版本标记重新下载）。
4. 重启查看器服务：`systemctl --user restart fenix-obsidian-viewer`（或对应系统单元）。
5. 验证：登录网关后打开 `/vault/<id>/Home.md`，能渲染且能编辑；编辑一篇笔记后
   `fob search` 能命中（watcher 轮询捕获）。

## 风险与对策

- **上游路由变更** → 深链 / 写策略前缀失效。对策：固定 commit + 升级步骤显式核对。
- **Obsidian bundle 下载失败** → 脚本明确报错并给出代理提示；查看器不可用不影响
  `fob` 查询链路（网关显示离线页）。
- **NTFS 上 inotify 不可靠** → 运行环境必须 `WATCH_POLLING=true`（`install.sh --server`
  生成的 `viewer.env` 已含），轮询间隔由 markport 默认值（约 3s）承担。
- **bundle 与 markport 版本耦合** → 两者同步固定，单动其一可能在 patch 脚本上失败；
  升级时一并更新。
