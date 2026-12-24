# ADR-006：网关采用 Node 零依赖实现

date: 2026-12-24
status: accepted

## Context

公网边缘需要：TLS 终结、PROXY v2 头解析、cookie 会话、按路径分流反代两个上游（fob API 与 markport），且 markport 的 WebSocket（`/api/watch`）要能双向搭管。备选 Caddy / nginx 引入系统依赖且 PROXY 头与子路径配置复杂；Python 标准库没有 WebSocket 代理能力。服务器已有 Node 24。

## Decision

网关 `server/gateway.mjs` 用 Node ≥ 18 标准库实现、**零 npm 依赖**：`net.createServer` 读 PROXY 头 → `sock.unshift` → `httpsServer.emit('connection')` 交接 TLS；`upgrade` 事件手工搭 WebSocket 管道。API 侧仍自行校验 token——网关只是第一道门，不是唯一防线。

## Consequences

- 网关随仓库分发即装即跑，无 `npm install`、无供应链面；markport 的 `npm install` 局限在 `vendor/` 内。
- HTTP 解析、路由、限流全部自写，边界情况（畸形头、半包）靠 `server/test/*.test.mjs` 字节级测试兜底；后续新增边缘行为（如新路由）要继续补测试而非引入框架。
- 深度防御成立：网关被绕过（例如本机直连 27124/27125，两者只绑 loopback）时 API 仍要求 Bearer token。
