# 公网访问
> 最后更新：2026-12-24 09:51 UTC+8

资料库经公网可达的服务面：查询 API、TLS 网关、鉴权与审计、Obsidian 网页查看器——从公网入口到数据端点的完整链路与安全边界。

## 能力页

| 能力页 | 简介 | 更新时间 |
|---|---|---|
| [查询 API](query-api.md) | `fob serve` HTTP JSON API：Bearer + scope 判权、路径穿越防护、盘离线语义 | 2026-12-24 09:51 |
| [TLS 网关](tls-gateway.md) | Node 零依赖公网入口：TLS 终结、PROXY v2 真实 IP、会话与路径分流 | 2026-12-24 09:51 |
| [鉴权与审计](auth-and-audit.md) | 设备 token 与会话生命周期、防爆破、JSONL 审计；状态存服务器本地 | 2026-12-24 09:51 |
| [Obsidian 网页查看器](obsidian-viewer.md) | markport 固定 commit 安装与运行配置、vault 深链、systemd 单元 | 2026-12-24 09:51 |
