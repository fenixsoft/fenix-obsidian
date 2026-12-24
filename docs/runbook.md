# 运维手册（runbook）

面向服务器管理员。部署顺序、凭据分发、离线语义、快照与证书更换。

## 1. 部署顺序（人工执行）

```bash
# ① 仓库 + harness 基础（venv / fob / skill 软链）
bash install.sh

# ② 服务器组件预演（只打印，不落位）
bash install.sh --server --dry-run

# ③ 服务器组件落位（viewer setup / server.yaml / 证书 / systemd 单元，不启动）
bash install.sh --server

# ④ 插入 USB 资料盘并初始化（幂等，绝不覆盖已有资料）
fob init --disk /mnt/usb-1tb --name fenix

# ⑤ 设置网页登录用户（只存哈希）+ 为 CLI/远程设备签发 token（只显示一次）
fob passwd icyfenix                 # 交互式输入两次；脚本可用 --stdin
fob token create --name 服务器 --scopes search,read

# ⑥ 确认时机后启动三个服务 + 快照定时器
bash install.sh --server --start

# ⑦ frp 预演 → 人工确认时机 → 应用（见 §2）
bash frp/apply.sh
bash frp/apply.sh --apply

# ⑧ 端到端探测
curl -k https://127.0.0.1:27123/healthz        # 经公网：https://home.icyfenix.cn:27123/healthz
fob search NAS                                  # 本地模式冒烟
```

其他机器接入：`bash install.sh && fob config set remote --url https://home.icyfenix.cn:27123 --token fob_… --pin sha256:…`。

## 2. frpc 重启的影响与时机

`frp/apply.sh --apply` 会 `systemctl restart frpc@remote`：

- **所有既有隧道瞬断数秒**：SSH 22222、DSH 3080、dashboard 8787 等。
- 只在加入新 proxy（27123）或改动配置时需要；`apply.sh` 幂等，片段已存在则不再追加。
- **自动化流程 MUST NOT 执行 `--apply`**——重启时机须人工确认（避开正在跑的长任务）。
- 重启后脚本逐条探测既有隧道与新 `/healthz`；任何 FAIL 先看 `journalctl -u frpc@remote`。
- **预检与自动回滚**（2026-12-24 实装事故加固）：frpc 对配置严格解码，任一未知字段即
   启动失败 → **全部隧道中断**（含 SSH / DSH web）。`apply.sh --apply` 追加后先 `frpc verify`
   解析配置，失败则回滚配置、不重启；重启后 frpc 未进入 active 自动回滚配置并再重启。
   PROXY 协议字段为 `transport.proxyProtocolVersion = "v2"`（frp ≥ 0.52 位于 `transport` 段，
   本机 frpc 0.68.1；旧版顶层写法会被拒载）。
- 回滚：恢复 `apply.sh` 输出的备份文件（`frpc.toml.bak-…`）并重启；或 `bash frp/apply.sh --remove`。
- frps 侧 27123 被占用时：改 `frpc-remote.snippet.toml` 的 `remotePort` 与
  `server.yaml` 的 `public_url`（两处），重跑 apply。

## 3. 证书指纹与 token 签发

- `fob init --server` 用 openssl 生成自签证书（SAN：home.icyfenix.cn / server.icyfenix.cn /
  127.0.0.1 / localhost，10 年）到 `~/.config/fenix-obsidian/tls/`，输出 SHA-256 指纹。
- **指纹分发**：把 `sha256:…` 发给每台客户端机器：
  `fob config set remote --url https://home.icyfenix.cn:27123 --token fob_… --pin sha256:…`。
  CLI 在 TLS 握手后、发送任何请求字节前校验指纹；不匹配即断开且 **token 不会发出**。
- **token 签发**：`fob token create --name <设备> --scopes search,read[,write,index] [--ttl 90d|never]`。
  只显示一次；`fob token list` 只有哈希与元数据；`fob token revoke <名称>` 即时生效。
- **浏览器登录**：网关 `/login` 用**用户名 + 密码**（凭据由 `fob passwd <用户名>` 设置，`server.yaml`
  的 `auth.users.<用户名>.password_hash` 只存 scrypt 加盐哈希）。勾选「记住我」会话 30 天，不勾 7 天
  （`auth.remember_days` / `auth.session_days` 可调）；设备 token 仅供 CLI 远程模式与程序调用 `/api/*`。
  `fob session list` / `fob session revoke <前缀|all>` 可踢下线（≤30 秒内生效）。
- **换正式证书**：替换 `server.yaml` 的 `tls.cert` / `tls.key` 两个文件路径（或直接覆盖
  `~/.config/fenix-obsidian/tls/` 下同名文件），重启网关；**新指纹必须重新分发**（各客户端
  `--pin` 更新），否则全部客户端 pin_mismatch 拒连——这是特性不是事故。

## 4. 盘离线语义

- 三个服务**都不依赖盘在线启动**；盘可随时拔走。
- 盘离线时：`/health`、`/api/status`、鉴权（401/403、会话校验）照常；
  数据类端点（search/read/render/list/tags/links/backlinks/open/add/index）一律
  `503 {"error":{"code":"disk_offline","hint":"USB 资料盘未插在服务器上"}}`，
  **不返回任何陈旧数据**。
- 网关对非 API 路径显示「资料库离线」页（每 ≤10 秒轮询一次状态）；`/healthz`、`/login` 照常。
- CLI 本地模式：`fob status` 给 `disk: missing` 与应插入的位置（退出码 0）。
- 恢复：插回盘后 watcher（10s 轮询）自动补增量，无需重启服务。

## 5. 快照与恢复

- `systemd` 每日 03:30 触发 `fob snapshot`：rsync `<盘>/fenix-obsidian/` →
  `/backup/fenix-obsidian/snapshots/YYYY-MM-DD/`，保留 14 天（`server.yaml: backup.keep_days`）。
- 手动立即快照：`fob snapshot`。盘离线时快照失败（journal 有记录），次日 timer 自动再试。
- **恢复**：把 `snapshots/<日期>/` 内容 rsync 回盘（或直接把备份目录当盘挂载只读查询——
  索引内是相对路径，可移植）：

  ```bash
  rsync -a /backup/fenix-obsidian/snapshots/2026-12-23/ /mnt/usb-1tb/fenix-obsidian/
  ```

- 公网可编辑的误删场景：找回上一日快照里对应文件拷回即可。

## 6. markport 升级

见 `viewer/SETUP.md`（固定 commit；升级 = 改 `viewer/setup.sh` 里的 commit → 重跑脚本 →
重启 viewer 单元 → 验证深链与编辑）。**不要**直接 `git pull` vendor/markport。

## 7. 常见故障

| 现象 | 处置 |
|---|---|
| `/healthz` 不通 | `journalctl --user -u fenix-obsidian-gateway`；先确认 API（27124）与 viewer（27125）在监听 |
| 全部客户端 pin_mismatch | 证书被更换/重新 init；确认是新证书后重新分发指纹 |
| 搜索结果为空但盘在 | `fob index` 看统计；`docs=0` 说明 vault 路径不对（`fob status` 核对 root/vault） |
| token 丢失 | 无法找回（只存哈希）；`fob token revoke` 旧的，重新签发 |
| 429 频发 | 某 IP 在爆破：`fob audit --tail 50` 定位来源，必要时防火墙封禁 |
| frpc 重启后起不来，journal 有 `unknown field "…"` | 配置字段与 frpc 版本不符（如 `proxyProtocolVersion` 须写在 `transport` 段）；`apply.sh` 已自动回滚。修正片段后先 `frpc verify -c /etc/frp/frpc-remote.toml` 再重跑 |
