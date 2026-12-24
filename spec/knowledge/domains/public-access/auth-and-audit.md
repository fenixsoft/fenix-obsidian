# 鉴权与审计

<!-- knowledge: capability=auth-and-audit rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

设备 token 与浏览器会话的生命周期管理、按真实来源 IP 的防爆破、JSONL 审计日志；鉴权状态全部存服务器本地，不随 USB 盘漂移。

## 规则

- 设备 token：`fob token create --name <设备> --scopes <列表> [--ttl 90d|never]` 生成 32 字节随机数的 base64url、以 `fob_` 前缀**只显示一次**（附一行可直接粘贴到目标机器的 `fob config set remote ...`）；状态库只存 `sha256(token)`、名称、scopes、`created_at`、`expires_at`、`last_used_at`（初始 null）、`revoked_at`；默认 TTL 90 天。`fob token list` 显示名称、scopes、时间，不能还原 token；`fob token revoke <name>` 即时生效。
- 浏览器会话：sid 为 32 字节随机数，状态库只存 `sha256(sid)` 与对应 token 名、`created_at`、`expires_at`（默认 7 天）、`ip`、`ua`、`revoked_at`；`fob session list` / `fob session revoke <sid前缀|all>` 可用；撤销后网关在 30 秒内（会话校验缓存 TTL）拒绝该 cookie。
- 鉴权状态存服务器本地：tokens / sessions / 审计存于 `server.yaml` 的 `state_db`（默认 `~/.local/share/fenix-obsidian/server.sqlite`）与同目录 `audit-YYYYMMDD.jsonl`，不放 USB 盘；盘离线时 token 校验仍正常（有效 200、无效 401）。
- 防爆破：网关与 API 对鉴权失败按来源 IP 计数，1 分钟内 ≥10 次失败进入指数退避（30 s 起、翻倍、上限 1 小时），退避中返回 429 `rate_limited` 与 `retry_after_s`；另设很高的全局限流只作兜底；单个来源的失败不影响其他来源。
- 审计日志为 JSONL，每行含 `ts`、`principal`（token 名或 `session:<前缀>` 或 `anonymous`）、`ip`、`op`、`arg`（截断到 200 字）、`status`、`ms`、`request_id`；不记录 token、cookie、资料内容或片段。`fob audit [--tail N] [--op X]` 可读。
- 查看器写操作留痕：网关对转发到 markport 的写动词请求（`POST/PUT/DELETE`，含 `/api/fs/*` 与 `/api/vaults/*`，成功与失败都记）各追加一行审计——`op` 形如 `viewer:POST /api/fs/write`、`principal` 为对应会话、`ip` 为真实来源 IP、`arg` 只含请求路径不含请求体；markport 的读流量不记审计。
- 凭据与秘密处理：token、私钥、`server.yaml`、机器级 `config.yaml` 文件权限一律 0600；任何日志 / 审计 / 错误输出不含完整 token。

## 代码锚点

- 主实现：`fob/auth.py`（token / 会话状态库）、`fob/audit.py`（JSONL 审计）
- 单源符号：`fob/auth.py`（token 与会话生命周期的唯一状态机）
- 消费方：`fob/serve/api.py`（Bearer 判权与会话内部端点）、`server/gateway.mjs`（登录、防爆破、viewer 写审计）
- 守卫测试：`tests/test_auth.py`、`server/test/gateway.test.mjs`

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录 token / 会话生命周期、防爆破、审计格式与凭据处理规则。
