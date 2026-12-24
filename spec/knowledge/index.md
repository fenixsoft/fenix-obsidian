# 知识真相源
> 最后更新：2026-12-24 09:51 UTC+8

spec/knowledge 是项目「系统现在是什么规则」的唯一真相源：一能力一页，只写当前生效的业务规则；SPEC delta 是历史输入，本目录是蒸馏后的当前态。

## 能力域

| 编号 | 能力域 | 简介 | 能力数量 | 更新时间 |
|---|---|---|---|---|
| 1.1 | [资料摄取](domains/content-pipeline/_domain.md) | 异构文档抽取为带定位段落，增量进入随盘走的 SQLite 三路索引 | 2 | 2026-12-24 09:51 |
| 1.2 | [检索与命令行](domains/search-and-cli/_domain.md) | `fob` CLI 双模式契约与三路混合检索、原文读取命令族 | 2 | 2026-12-24 09:51 |
| 1.3 | [公网访问](domains/public-access/_domain.md) | 查询 API、TLS 网关、鉴权审计与网页查看器构成的公网服务面 | 4 | 2026-12-24 09:51 |
| 1.4 | [Agent 集成与运维](domains/agent-and-ops/_domain.md) | Agent Skill 触发与分发、安装脚本、快照与防资料入库守卫 | 2 | 2026-12-24 09:51 |
