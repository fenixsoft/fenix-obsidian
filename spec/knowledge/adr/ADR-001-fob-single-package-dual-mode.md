# ADR-001：fob 单包双模式，核心逻辑只写一份

date: 2026-12-24
status: accepted

## Context

资料库既要能在插着 USB 盘的机器上直接查（无任何服务），也要能在任何地方的 harness 里经公网 HTTPS 查。同一套查询能力若按「本地进程」与「服务端」各写一份，抽取与检索规则必然漂移。语言栈上备选 Node 单文件（与 markport 同栈），但 fenix 生态、既有 PyMuPDF / python-docx 资产、Windows 笔记本本地模式都更契合 Python。

## Decision

`fob` 为 Python 3.10 单包、零外部服务。索引与抽取逻辑在本地模式（直读盘）与远端模式（API 薄客户端）之间只写一份：CLI 与 `fob serve` 的 API 调用同一套核心模块，远端客户端只是协议壳。两模式 JSON 输出契约完全一致。

## Consequences

- 后续任何检索 / 抽取规则的修改都天然双模式生效，不需要同步两份实现。
- CLI 命令面与 API 端点必须保持同构演进：新增数据能力时要同时落 CLI 子命令与 `/api/*` 端点，响应结构逐字段对齐。
- Python 版本下限 3.10 成为全项目约束；Windows 本地模式依赖同一解释器版本。
