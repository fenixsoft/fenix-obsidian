## ADDED Requirements

### Requirement: TLS 终结
网关 `server/gateway.mjs` MUST 以 Node ≥ 18 运行、**零 npm 依赖**，监听 `127.0.0.1:27123`（可配）并用 `server.yaml` 指定的证书 / 私钥终结 TLS；`fob init --server` MUST 用 openssl 生成自签证书（SAN：`home.icyfenix.cn`、`server.icyfenix.cn`、`127.0.0.1`、`localhost`，有效期 10 年）到 `~/.config/fenix-obsidian/tls/`，并输出 SHA-256 指纹供客户端固定。

#### Scenario: TLS 握手
- **WHEN** `curl --cacert <cert.pem> https://127.0.0.1:27123/healthz`
- **THEN** 返回 200 与 `{"ok": true}`

### Requirement: PROXY protocol v2 解析
网关 MUST 在 TLS 握手前读取并解析 PROXY v2 头（签名 `0D 0A 0D 0A 00 0D 0A 51 55 49 54 0A`，读满 16 + len 字节），把剩余字节 `unshift` 回 socket 后交给 TLS 层，并记录真实来源 IP；无 PROXY 头时 MUST 退回 socket 地址。来源 IP MUST 写入转发头 `X-Fob-Forwarded-For`。

#### Scenario: 解析真实 IP
- **WHEN** 测试客户端先发送 PROXY v2 头（源地址 `203.0.113.5`）再完成 TLS 握手并请求 `/healthz`
- **THEN** 响应 200，且网关访问日志记录的来源 IP 为 `203.0.113.5`

#### Scenario: 无 PROXY 头
- **WHEN** 直接以 TLS 连接（不经 frp）
- **THEN** 握手与请求正常，来源记为 `127.0.0.1`

### Requirement: 登录 / 登出 / 会话 cookie
`GET /login` MUST 返回无第三方资源的极简表单页；`POST /login`（`token=<设备token>`）MUST 调 API 创建会话并下发 cookie `fob_session=<sid>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=604800`；token 无效 MUST 返回 401 且计入防爆破；`POST /logout` MUST 撤销会话并清 cookie。

#### Scenario: 登录后可访问
- **WHEN** 未登录访问 `/` → 被重定向到 `/login`；用有效 token `POST /login` 后带 cookie 再访问 `/`
- **THEN** 第二次返回 200 且响应体为 markport 应用壳（含 `<div id="app"` 或等价标志）

### Requirement: 路由与反向代理
`/healthz` MUST 免鉴权返回 200。fob API 与 markport 同占 `/api/*` 前缀，网关 MUST 按**精确路径白名单**区分两个上游：`/api/search`、`/api/read`、`/api/render`、`/api/list`、`/api/tags`、`/api/links`、`/api/backlinks`、`/api/open`、`/api/add`、`/api/index`、`/api/status` 与 `/api/auth/session*` MUST 要求 `Authorization: Bearer`，透传到 `127.0.0.1:27124`（API 自行校验）；`/api/*` 的其余路径属于 markport 自身 API（`/api/fs/*`、`/api/vaults/*`、`/api/watch` 等），与其余非 API 路径和 WebSocket upgrade 一样 MUST 要求有效会话 cookie 后透传到 markport `127.0.0.1:27125`，否则 302 到 `/login`。网关 MUST 为每个请求**覆盖写入** `X-Fob-Forwarded-For`（取 PROXY v2 解析出的真实来源 IP，不得透传客户端自带的同名头，防伪造审计 IP）与 `X-Fob-Request-Id`。

#### Scenario: WebSocket 透传
- **WHEN** 已登录客户端发起 `GET /api/watch` 的 WebSocket upgrade
- **THEN** 收到 101，且之后双向消息可达 markport

### Requirement: 写策略
`server.yaml` 的 `viewer.writable` 默认 `true`（用户决定公网可编辑）。为 `false` 时网关 MUST 对 `PUT/POST/DELETE /api/fs/*` 与 `POST /api/vaults/{move,remove}` 返回 403，其余 GET 放行；`POST /api/vaults/open` MUST 始终放行。

#### Scenario: 只读模式拦截写
- **WHEN** `viewer.writable=false`，已登录会话 `PUT /api/fs/write`
- **THEN** 返回 403，`GET /api/fs/read` 仍 200

### Requirement: 资料库离线页
网关 MUST 周期（≤ 10 秒）经 loopback 携带 `X-Fob-Internal: <server.yaml 的 internal_secret>` 头查询 API `/api/status`（该头使 API 对此轮询免 Bearer 判权，与会话内部端点同一信任机制；网关自身不持有设备 token）；盘离线时对非 `/api/*`、非 `/healthz`、非 `/login` 的请求 MUST 返回 503 与"资料库离线"页面而不是转发给 markport。

#### Scenario: 离线页
- **WHEN** API 报告 `disk_offline`，已登录访问 `/vault/<id>/x`
- **THEN** 返回 503 与含"资料库离线"字样的 HTML
