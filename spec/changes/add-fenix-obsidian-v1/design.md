## Context

全新仓库，当前只有设计文档 `docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md`（已定稿，是本 SPEC 的技术真相源，本文只摘要决策与理由，细节以设计文档为准）。运行环境实测（2026-12-23）：服务器 Ubuntu 22.04 无桌面、Python 3.10.12、Node 24.19、SQLite 3.37.2（FTS5 可用，trigram 对 2 字中文无效）、RTX 4060 + torch 已装、PyMuPDF / python-docx / bs4 已装、缺 jieba / python-pptx；USB 盘 `/mnt/usb-1tb`（NTFS，udisks 自动挂载，可随时拔走）；frps 在 `64.90.17.236` 做纯 TCP 映射，`home.icyfenix.cn` 指向它，443 上是代理伪装证书、无可信证书；DSH 只扫 `~/.dsh/skills` 与 `~/.agents/skills`，Claude Code 扫 `~/.claude/skills`；Obsidian 官方 CLI 需桌面 App 运行，本机不可用。

约束：资料永不入库；公网入口只有 frp 映射的 27123；盘离线时鉴权仍要工作；实现 Agent 在隔离 worktree 内工作，不能做需人工门控的事（重启 frpc、在真盘上初始化、浏览器手动信任证书）。

## Goals / Non-Goals

**Goals:**
- 一条命令 `fob search "…"` 在任何装了本项目的 harness 里可用：盘在本地就直查，不在就经 `https://home.icyfenix.cn:27123` 查；两种模式 JSON 同构。
- 异构内容（md / pdf / docx / pptx / html）可被检索，中文两字词、IP / 型号码都能命中，向量可选且可降级。
- 公网入口具备 TLS、可撤销的设备 token、会话、防爆破、审计；盘离线时明确报 `disk_offline`。
- 浏览器里是真正的 Obsidian（markport），登录后可编辑。
- 通用 skill 能被 DSH 与 Claude Code（以及读 `~/.agents/skills` 的其他 harness）发现并正确触发。

**Non-Goals:**
- OCR、视频转写、浏览器内对话 UI、多用户、Obsidian Sync / Publish、远程管理 API、旧格式 .doc/.ppt 的原生解析。
- 在实现期完成"真部署"（真盘初始化、systemd 启动、frpc 重启）——这些是交付物 + dry-run / 预演，由人工触发。

## Decisions

1. **`fob` 用 Python 3.10 单包、零服务**。备选：Node 单文件（与 markport 同栈）——但 fenix 生态、现有 PyMuPDF / python-docx 资产、Windows 笔记本本地模式都更契合 Python；索引与抽取逻辑在本地模式（无服务）与远端模式（API）间**只写一份**。
2. **SQLite FTS5 双表 + jieba**：`fts_lex`（jieba `cut_for_search` 预分词，`bm25(10,4,1)` 列权重）负责中文词级 BM25；`fts_tri`（trigram）负责 IP / 型号 / 英文子串。备选：纯 trigram（2 字中文查不到，实测）、Whoosh / Tantivy / Meilisearch（额外依赖或服务，可移植性差）。SQLite 单文件随盘走，Windows / Linux 通用。
3. **向量为可选层而非硬依赖**：bge-small-zh-v1.5 以 float32 blob 存 SQLite，numpy 暴力余弦；模型缺失 → `meta.embeddings=disabled`，检索自动降级。备选：sqlite-vec / Chroma / Qdrant——多一个扩展或服务；个人库规模（数千–数万段落）暴力够用。
4. **RRF 融合**（k=60）：无需调三路分数量纲，实现简单、可解释；`sources[]` 保留来源便于调试与 skill 引导。
5. **网关用 Node 零依赖**：TLS、PROXY v2、cookie 会话、反向代理含 WebSocket upgrade 都在 Node 标准库能力圈内（`net.createServer` 读 PROXY 头 → `sock.unshift` → `httpsServer.emit('connection')`；`upgrade` 事件手工搭管）。备选：Caddy / nginx（新增系统依赖、PROXY 头与子路径配置复杂）、Python 手写 WS 代理（stdlib 无 WS）。API 侧仍自行校验 token，网关只是第一道门。
6. **鉴权状态放服务器本地 `server.sqlite`，不放 USB 盘**：盘会拔走；放盘上则盘离线时连 401 都答不出、token 还会随盘漂移到别的机器。
7. **自签证书 + 指纹固定**（用户决定）：`fob init --server` 用 openssl 生成含 4 个 SAN 的 10 年自签证书；CLI 以 `remote.pin`（DER 的 SHA-256）校验，`check_hostname=False` + 手动比对；网关证书路径可配置，日后放入正式证书两个文件即切换。备选：Let's Encrypt DNS-01（需 DNS API，用户选暂缓）。
8. **PROXY protocol v2 取真实 IP**：frp 纯 TCP 映射让网关只看到 127.0.0.1；frpc proxy 块加 `proxyProtocolVersion = "v2"`（frps 0.68.1 支持）。代价是 `frpc@remote` 必须重启一次（加 27123 映射本来就要重启），所有隧道瞬断数秒——由 `frp/apply.sh --apply` 人工触发，默认 dry-run。备选：全局限流（任何人都能把用户自己锁在外面，否决）。
9. **盘离线 = 明确报离线**（用户决定）：服务不依赖挂载单元启动；数据类端点 503 `disk_offline`；网关显示离线页；不做快照兜底只读。
10. **查看器 = markport 固定 commit**：原版 Obsidian 渲染器、Node 服务端模式、深链 `/vault/<id>/<path>`、`VAULT_REGISTRY` 放盘上保证 id 稳定、`WATCH_POLLING=true` 适配 NTFS。备选：Quartz / 自写渲染器（不是"真正的 Obsidian"）、Obsidian Publish（数据出本机）。markport 无鉴权 → 网关前置；公网可编辑（用户决定）→ 每日快照 + `viewer.writable` 开关。
11. **skill 安装 = 仓库 checkout 为真身，软链到 `~/.agents/skills` 与 `~/.claude/skills`**（Windows junction）：`git pull` 更新所有 harness，与 fenix-harness 既有模式一致。
12. **测试不依赖网络与模型**：PDF / DOCX / PPTX fixtures 由测试运行时用 PyMuPDF / python-docx / python-pptx 动态生成（仓库零二进制）；嵌入用确定性假嵌入器覆盖向量路径，真实模型测试自动 skip；PROXY v2 用测试客户端手发字节。

## Risks / Trade-offs

- [markport 年轻（v0.2.0），配置项或路由可能变] → 固定 commit，升级独立步骤；实施首日先跑通 `viewer/setup.sh` 与 `/vault/<id>/<path>`。
- [Obsidian bundle / 模型下载需经代理] → 脚本尊重 `HTTPS_PROXY`，失败给出明确提示与降级路径。
- [PROXY v2 + TLS 的 socket 交接在 Node 里偏底层] → 独立模块 `server/proxy-protocol.mjs` + 字节级单测；无头时退回 socket 地址。
- [frpc 重启瞬断 SSH 22222 / DSH 3080 / dashboard 8787] → 不由自动化触发；`apply.sh` 打印影响清单，重启后逐条探测既有隧道。
- [自签证书的浏览器警告] → runbook 说明；CLI 指纹固定防止中间人。
- [NTFS 上 chokidar / 符号链接行为差异] → 查看器开 `WATCH_POLLING`；我们的 watcher 用轮询 mtime；不依赖盘上符号链接。
- [jieba 首次加载约 1 s] → 服务端启动预热；CLI 本地模式可接受。
- [公网可编辑导致误删] → 每日快照 14 天 + `viewer.writable` 开关 + 会话可踢。
- [实现 Agent 做不了真部署] → 所有运维动作落位为脚本（默认 dry-run）+ 单测 / 预演；真部署在 SPEC 合并后由人工执行。

## Migration Plan

全新项目，无存量迁移。部署顺序（人工，见 `docs/runbook.md`）：`bash install.sh --server` → 插盘并 `fob init --disk /mnt/usb-1tb --name <vault>` → `fob token create` 分发 → `install.sh --server --start` 启动三个服务 → 约定时机执行 `frp/apply.sh --apply` → 经 `https://home.icyfenix.cn:27123/healthz` 端到端探测 → 其他机器 `bash install.sh && fob config set remote …`。回滚：停三个单元、`frp/apply.sh --apply --remove`（或恢复备份的 frpc 配置并重启）、删除 `~/.config/fenix-obsidian` 与 `~/.local/share/fenix-obsidian`；盘上数据不受影响。

## Open Questions

- markport `POST /api/vaults/open` 是否为首次打开 vault 所必需（决定只读模式下是否放行）——实施首日验证，当前按"始终放行"处理。
- frps 侧 27123 是否空闲——`apply.sh --apply` 后探测，被占则改端口（配置单点）。
- `sentence-transformers`（已有 torch）与 `fastembed`（ONNX，更轻）二选一作为默认嵌入后端——以 `requirements-embeddings.txt` 落地时的实际安装体积与 Windows 可用性决定，接口不变。
