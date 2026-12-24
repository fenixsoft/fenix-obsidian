# ADR-005：真实来源 IP 经 PROXY protocol v2 传递

date: 2026-12-24
status: accepted

## Context

公网入口走 frp 纯 TCP 映射，网关只能看到 frpc 的 `127.0.0.1`。防爆破按来源 IP 退避、审计记录真实 IP 都依赖真实地址。备选全局限流会让任何人都能把用户自己锁在外面，被否决。frps 0.68.1 支持 PROXY protocol v2。

## Decision

frpc proxy 块声明 `proxyProtocolVersion = "v2"`；网关在 TLS 握手前读满并解析 PROXY v2 头（16 + len 字节，签名 `0D 0A 0D 0A 00 0D 0A 51 55 49 54 0A`），剩余字节 `unshift` 回 socket 后交给 TLS 层；无 PROXY 头时退回 socket 地址。解析出的真实 IP 由网关**覆盖写入** `X-Fob-Forwarded-For`（不透传客户端自带同名头，防伪造审计 IP），API 审计取该头。代价：`frpc@remote` 必须重启一次（加 27123 映射本来就要重启），所有隧道瞬断数秒，由 `frp/apply.sh --apply` 人工触发、默认 dry-run。

## Consequences

- 防爆破的按 IP 退避对公网真实来源成立，单来源失败不影响其他来源。
- PROXY v2 + TLS 的 socket 交接是 Node 里偏底层的操作：独立模块 `server/proxy-protocol.mjs` + 字节级单测隔离复杂度。
- 本地直连（不经 frp）时来源记 socket 地址，行为一致。
- 后续任何新增的边缘组件若想取真实 IP，必须走同一 PROXY v2 解析，不得各自发明。
