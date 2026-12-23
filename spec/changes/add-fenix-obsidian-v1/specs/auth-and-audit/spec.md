## ADDED Requirements

### Requirement: 设备 token 生命周期
`fob token create --name <设备> --scopes <列表> [--ttl 90d|never]` MUST 生成 32 字节随机数的 base64url 形式并以 `fob_` 前缀**只显示一次**；状态库 MUST 只存 `sha256(token)`、名称、scopes、`created_at`、`expires_at`、`last_used_at`（初始 null）、`revoked_at`。默认 TTL 90 天。`fob token list` MUST 显示名称、scopes、创建 / 过期 / 最近使用时间，MUST NOT 能还原 token；`fob token revoke <name>` MUST 即时生效。

#### Scenario: 创建与列表
- **WHEN** `fob token create --name 公司电脑 --scopes search,read` 后执行 `fob token list`
- **THEN** 创建命令输出含完整 token 与一行可直接粘贴到目标机器的 `fob config set remote ...`；列表含 `公司电脑` 与 scopes，但不含完整 token

#### Scenario: 撤销即时生效
- **WHEN** 撤销一个刚用过的 token 后再用它调用 `/api/search`
- **THEN** 返回 401

### Requirement: 浏览器会话
会话 sid MUST 为 32 字节随机数，状态库只存 `sha256(sid)`、对应 token 名、`created_at`、`expires_at`（默认 7 天）、`ip`、`ua`、`revoked_at`；`fob session list` / `fob session revoke <sid前缀|all>` MUST 可用；撤销后网关 MUST 在 30 秒内（会话校验缓存 TTL）拒绝该 cookie。

#### Scenario: 踢下线
- **WHEN** 对某会话执行 `fob session revoke <前缀>` 后等待 ≤ 30 秒再带原 cookie 访问 `/`
- **THEN** 被重定向到 `/login`

### Requirement: 鉴权状态存服务器本地
tokens / sessions / 审计 MUST 存于 `server.yaml` 的 `state_db`（默认 `~/.local/share/fenix-obsidian/server.sqlite`）与同目录下的 `audit-YYYYMMDD.jsonl`，MUST NOT 存在 USB 盘上；盘离线时 token 校验 MUST 仍然正常。

#### Scenario: 盘离线不影响鉴权
- **WHEN** 盘未挂载时用有效 / 无效 token 分别调用 `/api/status`
- **THEN** 分别得到 200 与 401

### Requirement: 防爆破
网关与 API MUST 对鉴权失败按来源 IP 计数：1 分钟内 ≥ 10 次失败后进入指数退避（30 s 起、翻倍、上限 1 小时）；MUST 另设很高的全局限流只作兜底，单个来源的失败 MUST NOT 导致其他来源被锁。

#### Scenario: 触发退避
- **WHEN** 同一 IP 在 1 分钟内连续 11 次错误 token
- **THEN** 第 11 次起返回 429 `{"error": {"code": "rate_limited", "retry_after_s": n}}`，另一 IP 同时请求仍按正常结果返回

### Requirement: 审计日志
审计 MUST 为 JSONL，每行含 `ts`、`principal`（token 名或 `session:<前缀>` 或 `anonymous`）、`ip`、`op`、`arg`（截断到 200 字）、`status`、`ms`、`request_id`；MUST NOT 记录 token、cookie、资料内容或片段。`fob audit [--tail N] [--op X]` MUST 可读。网关 MUST 对转发到 markport 的写动词请求（`POST/PUT/DELETE`，含 `/api/fs/*` 与 `/api/vaults/*`，成功与失败都记）各追加一行审计：`op` 形如 `viewer:POST /api/fs/write`、`principal` 为对应会话、`ip` 为真实来源 IP、`arg` 只含请求路径不含请求体；markport 的读流量 MUST NOT 记审计。

#### Scenario: 审计可读且不泄密
- **WHEN** 用有效 token 搜索 "NAS" 后执行 `fob audit --tail 5`
- **THEN** 能看到该 `search` 记录（`arg` 含 `NAS`），且日志全文中找不到 token 字符串与任何 snippet 文本

### Requirement: 凭据与秘密处理
token、私钥、`server.yaml`、机器级 `config.yaml` 文件权限 MUST 为 0600；任何日志 / 审计 / 错误输出 MUST NOT 含完整 token。

#### Scenario: 权限与日志
- **WHEN** 创建 token 并触发一次鉴权失败
- **THEN** 相关文件权限为 0600，`grep` 日志目录找不到完整 token

#### Scenario: 查看器写操作留痕
- **WHEN** 已登录会话在 `viewer.writable=true` 时经网关 `POST /api/fs/write` 写入一篇笔记
- **THEN** 当日审计新增一行 `op: "viewer:POST /api/fs/write"`、`principal` 为 `session:<前缀>`、`ip` 为真实来源 IP，且不含笔记内容
