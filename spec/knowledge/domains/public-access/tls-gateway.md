# TLS 网关

<!-- knowledge: capability=tls-gateway rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

Node 零依赖 TLS 网关（`127.0.0.1:27123`，公网唯一入口）：终结 TLS、解析 PROXY v2 取真实 IP、发会话 cookie，并按精确路径白名单把流量分给 fob API 与 markport 查看器。

## 规则

- Node ≥ 18 运行、零 npm 依赖；用 `server.yaml` 指定的证书 / 私钥终结 TLS。`fob init --server` 用 openssl 生成自签证书（SAN：`home.icyfenix.cn`、`server.icyfenix.cn`、`127.0.0.1`、`localhost`，有效期 10 年）到 `~/.config/fenix-obsidian/tls/`，并输出 SHA-256 指纹供客户端固定。
- PROXY protocol v2：在 TLS 握手前读取并解析 PROXY v2 头（签名 `0D 0A 0D 0A 00 0D 0A 51 55 49 54 0A`，读满 16 + len 字节），剩余字节 `unshift` 回 socket 后交给 TLS 层；无 PROXY 头时退回 socket 地址。解析出的真实来源 IP 写入转发头 `X-Fob-Forwarded-For`。
- 登录 / 登出：`GET /login` 返回无第三方资源的极简表单页；`POST /login`（`token=<设备token>`）调 API 创建会话并下发 cookie `fob_session=<sid>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=604800`；token 无效 401 且计入防爆破；`POST /logout` 撤销会话并清 cookie。未登录访问受保护路径被 302 到 `/login`。
- 路由与反代：`/healthz` 免鉴权返回 200。fob API 与 markport 同占 `/api/*` 前缀，按**精确路径白名单**区分两个上游——fob API 端点（`/api/search`、`/api/read`、`/api/render`、`/api/list`、`/api/tags`、`/api/links`、`/api/backlinks`、`/api/open`、`/api/add`、`/api/index`、`/api/status`）与 `/api/auth/session*` 要求 `Authorization: Bearer`，透传 `127.0.0.1:27124`（API 自行校验）；其余 `/api/*`（markport 自身 API，如 `/api/fs/*`、`/api/vaults/*`、`/api/watch`）与其余非 API 路径及 WebSocket upgrade 一样，要求有效会话 cookie 后透传 markport `127.0.0.1:27125`。
- 网关为每个请求**覆盖写入** `X-Fob-Forwarded-For`（取 PROXY v2 解析出的真实来源 IP，不透传客户端自带的同名头，防伪造审计 IP）与 `X-Fob-Request-Id`。
- 写策略：`server.yaml` 的 `viewer.writable` 默认 `true`（公网可编辑）。为 `false` 时对 `PUT/POST/DELETE /api/fs/*` 与 `POST /api/vaults/{move,remove}` 返回 403，其余 GET 放行；`POST /api/vaults/open` 始终放行。
- 资料库离线页：周期（≤10 秒）经 loopback 携带 `X-Fob-Internal: <internal_secret>` 查询 API `/api/status`（该头使 API 对此轮询免 Bearer 判权；网关自身不持有设备 token）；盘离线时对非 `/api/*`、非 `/healthz`、非 `/login` 的请求返回 503 与「资料库离线」页面，不转发给 markport。

## 代码锚点

- 主实现：`server/gateway.mjs`、`server/proxy-protocol.mjs`、`server/ratelimit.mjs`
- 单源符号：`server/proxy-protocol.mjs`（PROXY v2 字节级解析与 socket 交接）
- 消费方：`systemd/fenix-obsidian-gateway.service`；公网入口 `https://home.icyfenix.cn:27123`（frp 映射）
- 守卫测试：`server/test/gateway.test.mjs`、`server/test/proxy-protocol.test.mjs`（`node --test`，PROXY v2 用测试客户端手发字节）

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录 TLS 终结、PROXY v2、会话登录、路径白名单分流、写策略与离线页规则。
