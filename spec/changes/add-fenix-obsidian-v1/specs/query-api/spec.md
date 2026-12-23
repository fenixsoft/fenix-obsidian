## ADDED Requirements

### Requirement: API 端点与 Bearer 鉴权
`fob serve` MUST 在 `server.yaml` 指定的 host/port（默认 `127.0.0.1:27124`）提供：`GET /health`（免鉴权，返回 `{"ok": true, "version"}`）、`POST /api/search`、`GET /api/read`、`GET /api/render`、`GET /api/list`、`GET /api/tags`、`GET /api/links`、`GET /api/backlinks`、`GET /api/open`、`POST /api/add`、`POST /api/index`、`GET /api/status`。除 `/health` 外每个请求 MUST 带 `Authorization: Bearer <token>`，API **自身**校验 token（不依赖网关），按 scope 判权：`search` → search/list/tags/links/backlinks；`read` → read/render/open/status；`write` → add；`index` → index。

#### Scenario: 无 token
- **WHEN** 不带 Authorization 调用 `POST /api/search`
- **THEN** 返回 401 与 `{"error": {"code": "unauthorized"}}`

#### Scenario: scope 不足
- **WHEN** 用只有 `search` scope 的 token 调用 `GET /api/read`
- **THEN** 返回 403 与 `{"error": {"code": "forbidden"}}`

### Requirement: 响应与 CLI 同构
每个 `/api/*` 的 JSON 响应体 MUST 与同名 CLI 命令的本地 JSON 一致（API 响应 `_mode` 为 `"remote"` 由客户端补充，服务端不输出该字段）。

#### Scenario: search 对齐
- **WHEN** 对同一查询分别调用 `fob search x` 与 `POST /api/search {"query": "x"}`
- **THEN** 两者 JSON 键集合一致

### Requirement: 路径穿越防护
所有以 `relpath` 为参数的端点 MUST 把解析后的绝对路径限制在 vault 根内：`resolve()` 后 MUST 等于根或以 `root + 路径分隔符` 为前缀（用 `Path.relative_to(root)` 判定或等价写法），MUST NOT 用裸 `startswith(root)`——同级兄弟目录 `vault-evil` 会绕过该判据。不满足时返回 400 `invalid_path`。

#### Scenario: 穿越尝试
- **WHEN** `GET /api/read?relpath=../../etc/passwd`
- **THEN** 返回 400，且不读取任何文件

### Requirement: 盘离线语义
每次数据类请求 MUST 检查盘已挂载且 `.fob-disk` 存在。离线时 `/health`、`/api/status`、鉴权失败（401/403）MUST 照常；`search/read/render/list/tags/links/backlinks/open/add/index` MUST 返回 503 与 `{"error": {"code": "disk_offline", "hint": "USB 资料盘未插在服务器上"}}`，MUST NOT 返回任何陈旧数据。`/api/status` MUST 额外接受来自 loopback 且带 `X-Fob-Internal: <internal_secret>` 的请求并对其免 Bearer 判权（供网关离线轮询；网关不持有设备 token）。

#### Scenario: 模拟离线
- **WHEN** 把 `vault.path` 指向不存在的目录后依次调用 `/health`、`POST /api/search`、`GET /api/status`
- **THEN** 分别得到 200、503 `disk_offline`、200（`status.disk: "missing"`）

### Requirement: 请求大小与幂等保护
JSON 请求体上限 1 MB、`/api/add` multipart 上限 100 MB，超限 MUST 返回 413；每个响应 MUST 带 `X-Fob-Request-Id`。

#### Scenario: 超限
- **WHEN** 提交 2 MB 的 JSON 到 `/api/search`
- **THEN** 返回 413

### Requirement: 供网关调用的会话内部端点
API MUST 提供 `POST /api/auth/session`（body `{"token": ...}` → `{"sid", "expires_at"}`）、`GET /api/auth/session/<sid>`（有效 → 200 `{"principal": ..., "scopes": ...}`，否则 404）、`DELETE /api/auth/session/<sid>`。这三个端点 MUST 只接受来自 loopback 且带 `X-Fob-Internal: <server.yaml 的 internal_secret>` 的请求。

#### Scenario: 创建 / 校验 / 撤销
- **WHEN** 网关用有效 token 创建会话、校验、撤销、再校验
- **THEN** 依次得到 200、200、204、404

### Requirement: 审计写入
每个 `/api/*` 请求（含鉴权失败）MUST 追加一行审计记录（见 auth-and-audit），`ip` 取 `X-Fob-Forwarded-For`（网关写入）否则 socket 对端。

#### Scenario: 搜索留痕
- **WHEN** 用有效 token 搜索一次
- **THEN** 当日审计文件新增一行 `op: "search"` 且不含返回的任何片段文本
