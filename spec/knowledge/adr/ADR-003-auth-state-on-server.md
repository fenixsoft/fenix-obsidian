# ADR-003：鉴权状态存服务器本地，不放 USB 盘

date: 2026-12-24
status: accepted

## Context

系统有两块持久化位置：随身的 USB 盘（数据真相源，会拔走、可能插到别的机器）与常驻服务器。token、会话、审计这类鉴权状态放在哪一块？放盘上则盘离线时连 401 都答不出（鉴权瘫痪），且 token 会随盘漂移到任何插上它的机器。

## Decision

tokens / sessions / 审计一律存服务器本地 `state_db`（默认 `~/.local/share/fenix-obsidian/server.sqlite` 与同目录 `audit-*.jsonl`），绝不放 USB 盘。盘离线不影响 token 校验：鉴权层照常工作，只有数据类请求报 `disk_offline`。

## Consequences

- 换服务器或重装系统需要重建 `server.sqlite` 并重新签发 token；盘上的资料与索引不受影响。
- 盘插到别的机器不带来任何凭据，泄露面收敛。
- 「盘离线时鉴权仍可用」成为所有服务端能力的固定语义，后续涉及状态的新功能（如更多会话类型）须继续遵守「状态在服务器、数据在盘」的二分。
