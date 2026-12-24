# 查询 API

<!-- knowledge: capability=query-api rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

`fob serve` 提供的 HTTP JSON API（默认 `127.0.0.1:27124`）：Bearer token + scope 判权的唯一数据面，CLI 远端模式与网关反代都打到这里。

## 规则

- 端点：`GET /health`（免鉴权，返回 `{"ok": true, "version"}`）、`POST /api/search`、`GET /api/read`、`GET /api/render`、`GET /api/list`、`GET /api/tags`、`GET /api/links`、`GET /api/backlinks`、`GET /api/open`、`POST /api/add`、`POST /api/index`、`GET /api/status`。
- API **自身**校验 token（不依赖网关），按 scope 判权：`search` → search/list/tags/links/backlinks；`read` → read/render/open/status；`write` → add；`index` → index。无 token 401 `unauthorized`，scope 不足 403 `forbidden`。
- 每个 `/api/*` 的 JSON 响应体与同名 CLI 命令的本地 JSON 一致；`_mode: "remote"` 由客户端补充，服务端不输出该字段。
- 路径穿越防护：所有以 `relpath` 为参数的端点把解析后的绝对路径限制在 vault 根内——`resolve()` 后等于根或以 `root + 路径分隔符` 为前缀（用 `Path.relative_to(root)` 判定或等价写法），不得用裸 `startswith(root)`（同级兄弟目录会绕过）。不满足返回 400 `invalid_path`。
- 盘离线语义：每次数据类请求检查盘已挂载且 `.fob-disk` 存在；离线时 `/health`、`/api/status`、鉴权失败（401/403）照常，search/read/render/list/tags/links/backlinks/open/add/index 一律 503 `disk_offline`（hint 说明 USB 资料盘未插在服务器上），不返回任何陈旧数据。
- `/api/status` 额外接受来自 loopback 且带 `X-Fob-Internal: <internal_secret>` 的请求并免 Bearer 判权（供网关离线轮询，网关不持有设备 token）。
- 请求上限：JSON 请求体 1 MB、`/api/add` multipart 100 MB，超限 413；每个响应带 `X-Fob-Request-Id`。
- 会话内部端点（供网关调用）：`POST /api/auth/session`（body `{"token": ...}` → `{"sid", "expires_at"}`）、`GET /api/auth/session/<sid>`（有效 200 返回 principal 与 scopes，否则 404）、`DELETE /api/auth/session/<sid>`（204）。只接受 loopback 且带 `X-Fob-Internal: <server.yaml 的 internal_secret>` 的请求。
- 审计：每个 `/api/*` 请求（含鉴权失败）追加一行审计记录（格式见 auth-and-audit 能力页）；`ip` 取 `X-Fob-Forwarded-For`（网关写入）否则 socket 对端。

## 代码锚点

- 主实现：`fob/serve/api.py`
- 单源符号：`fob/serve/api.py`（路由、判权与盘离线判定）
- 消费方：`fob/serve/remote.py`（CLI 远端薄客户端）、`server/gateway.mjs`（`/api/*` 白名单反代上游）
- 守卫测试：`tests/test_api.py`、`tests/test_e2e.py`

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录端点与判权、路径穿越防护、盘离线语义与请求上限规则。
