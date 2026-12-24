# ADR 索引

> 最后更新：2026-12-24 09:51 UTC+8

架构决策记录：只收跨 SPEC 约束实现空间的裁定，宁缺勿滥。

| 编号 | 状态 | 摘要 |
|---|---|---|
| [ADR-001](ADR-001-fob-single-package-dual-mode.md) | accepted | `fob` Python 单包双模式，索引与抽取核心逻辑本地 / 远端只写一份 |
| [ADR-002](ADR-002-sqlite-hybrid-retrieval-stack.md) | accepted | 检索栈全内嵌 SQLite：FTS5 双表 + jieba + 可降级向量，RRF 融合 |
| [ADR-003](ADR-003-auth-state-on-server.md) | accepted | 鉴权状态存服务器本地 `server.sqlite`，不放 USB 盘 |
| [ADR-004](ADR-004-disk-offline-explicit.md) | accepted | 盘离线明确报 `disk_offline`，不做快照只读兜底 |
| [ADR-005](ADR-005-proxy-protocol-v2-real-ip.md) | accepted | 真实来源 IP 经 PROXY protocol v2 传递，网关覆盖写入转发头 |
| [ADR-006](ADR-006-node-zero-dep-gateway.md) | accepted | 网关 Node 零依赖实现，TLS / PROXY / 反代 / WebSocket 全标准库 |
| [ADR-007](ADR-007-self-signed-cert-pin.md) | accepted | 自签证书 + CLI 指纹固定，正式证书为既定升级路径 |
