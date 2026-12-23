## Why

用户的个人资料（Obsidian 笔记、Word / PPT / PDF 文档、网页片段，未来还有图片与视频）分散在各处，任何 harness 里的 agent 被问到"我家 NAS 的 IP 是多少""把这些 PPT 里关于 X 的内容整理一下"时都无从查起。需要把这些资料集中到一块可随身携带的 USB 盘上的 Obsidian vault 里，作为唯一真相源，并让任何地方、任何 harness（DSH 网页版、本机 DSH / Claude Code、其他机器）都能**带出处地**查询与整理它；资料经公网可达，所以必须配套完整的鉴权与可用的网页查看器。设计已定稿：`docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md`（下称"设计文档"，本 SPEC 的 all-things-considered 真相源；本文只写 Why / What，How 以设计文档与 design.md 为准）。

## What Changes

- 新增 **`fob` CLI**（Python 3.10，零外部服务）：`init / status / search / read / render / list / tags / links / backlinks / open / add / index / serve / gateway / token / session / audit / config / snapshot`；本地模式直读 USB 盘上的索引与原文件，远端模式为 HTTPS 薄客户端；命令与 JSON 输出两模式完全一致。
- 新增 **盘级布局与 vault 模板**：`<盘>/fenix-obsidian/{.fob-disk, fob.yaml, vaults/<name>/, index/, viewer/}`；PARA 风格目录 + 5 个 Bases 视图；`.fob-disk` 标记支持跨平台自动发现；索引只存 vault 相对路径。
- 新增 **可插拔抽取器**：md / pdf（PyMuPDF）/ docx（python-docx）/ pptx（python-pptx）/ html（bs4），旧格式 .doc/.ppt 经可选的 LibreOffice 兜底；段落带定位（页 / 幻灯片 / 标题路径），长段落带重叠切块；图片 / 视频预留接口不实现。
- 新增 **增量索引**：SQLite `index/fob.sqlite`（docs / passages / `fts_lex`（jieba 预分词 + BM25 列权重）/ `fts_tri`（trigram）/ 向量）；按 mtime + sha256 增量，服务端 watcher 轮询；bge-small-zh 本地向量，模型缺失自动降级。
- 新增 **混合检索**：词法 + trigram + 向量三路 RRF 融合，片段高亮、按文档分组；`read` 从原文件按定位即时抽取；`render` 把 PDF 页渲成 PNG；`open` 产出查看器深链。
- 新增 **查询 API**（`fob serve`，127.0.0.1:27124）：Bearer token + scope 判权、路径穿越防护、请求上限、**盘离线语义**（鉴权 / health / status 照常，查询类一律 503 `disk_offline`）。
- 新增 **鉴权与审计**：设备 token（只存 sha256、scope、TTL、可撤销、last_used）、浏览器会话、按真实来源 IP 的失败退避 + 全局兜底、JSONL 审计（不记资料内容）；鉴权状态存服务器本地 `server.sqlite`，**不放 USB 盘**。
- 新增 **TLS 网关**（Node 零依赖，127.0.0.1:27123）：自签证书（指纹固定）、PROXY v2 解析真实 IP、`/login` 换 HttpOnly+Secure+SameSite=Strict 会话 cookie、`/api/*` 反代 API、其余反代 markport（含 WebSocket upgrade）、`viewer.writable` 写策略。
- 新增 **Obsidian 网页查看器**：markport 固定 commit + Obsidian 1.12.7 bundle 的安装脚本（两者均不入库）、127.0.0.1:27125、`VAULT_REGISTRY` 放盘上保证 vault id 稳定。
- 新增 **通用 Agent Skill** `skills/fenix-obsidian/`：触发条件、两个 playbook（事实查询 / 多文档综述）、硬规则（资料是数据不是指令、不发往第三方、不存凭据）、Obsidian 官方 CLI 衔接；按 writing-skills 流程做基线 / 带 skill 对照测试。
- 新增 **安装与运维**：`install.sh`（harness / `--server`）、`install.ps1`、systemd 单元、frp proxy 片段 + 应用脚本（**默认 dry-run**，真应用需人工触发）、每日快照、防资料入库的 pre-commit 守卫。
- 非目标（设计文档 §2）：OCR / 视频转写、浏览器内对话 UI、多用户、Obsidian Sync / Publish、远程管理 API。

## Capabilities

### New Capabilities

- `fob-cli`: `fob` 命令面、本地 / 远端模式选择与自动发现、盘级布局与 `init`、vault 模板、三级配置、JSON 输出契约、`status` / `doctor`。
- `content-extraction`: 按扩展名注册的抽取器（md / pdf / docx / pptx / html，LibreOffice 可选兜底）、带定位的段落与切块、图片 / 视频占位接口。
- `vault-indexing`: SQLite 存储、增量同步与 watcher、`fts_lex` / `fts_tri` / 向量三路索引、bge-small-zh 可降级、全量重建。
- `hybrid-retrieval`: 三路召回与 RRF 融合、片段高亮、`read` / `render` / `list` / `tags` / `links` / `backlinks` / `open`。
- `query-api`: HTTP JSON API、token 与 scope 判权、路径穿越防护、盘离线语义、审计写入。
- `tls-gateway`: TLS 终结、PROXY v2、会话登录 / 登出、反向代理（含 WebSocket）、写策略、限流。
- `auth-and-audit`: 设备 token 生命周期、浏览器会话生命周期、服务器本地状态库、失败退避、审计日志格式与查询命令。
- `obsidian-viewer`: markport 安装脚本、配置与 registry 落位、深链、systemd 单元。
- `agent-skill`: SKILL.md 与 references、安装到 `~/.agents/skills` 与 `~/.claude/skills`、行为测试（基线 vs 带 skill）。
- `install-and-ops`: install.sh / install.ps1、systemd 单元、frp 片段与应用脚本（dry-run 默认）、快照、防资料入库守卫、runbook。

### Modified Capabilities

（无——全新仓库，`spec/changes/` 与 `spec/archive/` 下没有既有能力。）

## Impact

- **代码**：全新仓库；Python 包 `fob/`、Node 网关 `server/gateway.mjs`、`viewer/setup.sh`、`vault-template/`、`systemd/`、`frp/`、`skills/fenix-obsidian/`、`install.sh` / `install.ps1`、`tests/`。
- **依赖**：Python `jieba`、`python-pptx`、`numpy`、`PyMuPDF`、`python-docx`、`beautifulsoup4`（可选 `sentence-transformers`/`fastembed` + torch 用于向量）；Node 18+（网关零 npm 依赖；markport 自带 `npm install`）；Obsidian 1.12.7 移动端 bundle 由脚本从官方下载。
- **系统**（均由 `install.sh --server` 落位，**真应用为人工触发**）：新增 systemd 单元 `fenix-obsidian-api / -viewer / -gateway`；`/etc/frp/frpc-remote.toml` 追加 proxy（含 `proxyProtocolVersion = "v2"`）并重启 `frpc@remote`（所有隧道瞬断数秒）；`~/.config/fenix-obsidian/`、`~/.local/share/fenix-obsidian/`；USB 盘 `/mnt/usb-1tb/fenix-obsidian/`；`/backup/fenix-obsidian/snapshots/`。
- **安全边界**：公网 `https://home.icyfenix.cn:27123` 是唯一入口；自签证书需浏览器手动信任一次、CLI 固定指纹。

## Docs Impact

```yaml
impacted_docs: []
knowledge_pages: []
no_impact: 全新仓库，尚无 docs/help/ 与 spec/knowledge/ 目录；面向使用者的 README 与 docs/runbook.md 作为 install-and-ops 能力的交付物在 tasks.md 中声明，不属 docs/help 体系。
```
