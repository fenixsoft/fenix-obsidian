# spec/knowledge

知识真相源：只写当前生效的业务规则，一能力一页。能力按业务域聚类，域导航页 `_domain.md` 与总目录 `index.md` 维护索引。SPEC（`spec/changes/`）是变更历史，本目录是蒸馏后的当前态。

## 域命名 → 业务含义

| 域目录 | 业务含义 |
|---|---|
| content-pipeline | 资料摄取：异构文档抽取为带定位段落并增量写入随盘索引 |
| search-and-cli | 检索与命令行：`fob` 命令面、双模式契约与混合检索读取 |
| public-access | 公网访问：查询 API、TLS 网关、鉴权审计与网页查看器 |
| agent-and-ops | Agent 集成与运维：Skill 分发、安装脚本、快照与入库守卫 |
