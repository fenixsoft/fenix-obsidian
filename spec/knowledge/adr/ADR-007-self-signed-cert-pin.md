# ADR-007：自签证书 + 客户端指纹固定

date: 2026-12-24
status: accepted

## Context

公网入口 `home.icyfenix.cn:27123` 需要 TLS，但域名指向的是 frps 做纯 TCP 映射，443 上是代理伪装证书、拿不到该域名的可信证书；Let's Encrypt DNS-01 需要 DNS API，用户选暂缓。

## Decision

用户裁定：`fob init --server` 用 openssl 生成含 4 个 SAN（`home.icyfenix.cn`、`server.icyfenix.cn`、`127.0.0.1`、`localhost`）的 10 年自签证书，落 `~/.config/fenix-obsidian/tls/`。CLI 以 `remote.pin`（证书 DER 的 SHA-256）校验：`check_hostname=False` + 手动比对指纹，指纹不匹配时不发送 token。浏览器需手动信任一次。网关证书路径可配置，日后放入正式证书两个文件即切换。

## Consequences

- 无证书续期负担（10 年）、无 DNS API 依赖；CLI 侧防中间人由指纹固定保证。
- 浏览器首次访问有证书警告，runbook 负责解释；信任是手工动作。
- 换正式证书是既定升级路径：替两个文件 + 更新客户端 `remote.pin`，网关与 API 逻辑不变。
