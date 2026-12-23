# fenix-obsidian

以 Obsidian vault（放在 USB 外接磁盘上）为个人资料唯一真相源，让任何 harness（DSH / Claude Code / Codex …）里的 agent 都能**本地直查**或**经 frp 远程查询**，并在浏览器里以真正的 Obsidian 界面阅读与编辑。

- **资料**在 USB 盘上，**代码**在这个仓库；仓库永不包含任何资料、索引或证书（pre-commit 守卫拦截）。
- 查询层 `fob`：jieba + BM25、trigram 子串、本地向量（可降级）三路召回，RRF 融合，片段带页码 / 幻灯片 / 标题定位与可点开的查看器链接。
- 鉴权：TLS（自签 + 指纹固定）、设备 token（哈希存储、scope、可撤销）、浏览器会话、防爆破、审计。
- 查看器：[markport](https://github.com/MusiCode1/markport)（固定 commit）把 Obsidian 原版渲染器跑在浏览器里，经网关鉴权。

## 快速开始（任何一台机器）

```bash
git clone <本仓库> && cd fenix-obsidian
bash install.sh          # .venv + pip + fob 软链 + skill 软链到 ~/.agents/skills 与 ~/.claude/skills
fob status               # 报 not_configured 属预期
```

装好 skill 后，任何 harness 里问「我的 NAS IP 是多少」「把这些 PPT 里关于 X 的整理一下」
即自动触发 `fob` 查询流程。

### 本地模式（盘插在本机）

```bash
fob init --disk /mnt/usb-1tb --name fenix   # 初始化盘级布局（幂等）
fob search "NAS 管理地址"                    # 混合检索（首次自动建索引）
fob read 40-References/文档.pdf --page 2     # 按定位读原文
fob add 报告.pptx                            # 存入 00-Inbox 并增量索引
```

### 远程模式（盘在服务器）

```bash
fob config set remote --url https://home.icyfenix.cn:27123 --token fob_… --pin sha256:…
fob search "NAS"          # 与本地完全同构的 JSON，多一个 _mode: remote
```

token 由服务器管理员 `fob token create` 签发（只显示一次）；指纹 `sha256:…` 来自
`fob init --server` 输出，防中间人。

## 服务器部署

见 [`docs/runbook.md`](docs/runbook.md)（部署顺序、frp 重启影响、指纹与 token 分发、
盘离线语义、快照恢复、换证书、markport 升级）。

## 开发

```bash
pip install -r requirements.txt
pytest -q                  # Python 全量
node --test "server/test/*.test.mjs"   # 网关（零 npm 依赖）
python3 tests/skill/run.py # skill 行为对照（需 claude CLI；不可用则 skipped）
```

设计文档（已定稿）：[`docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md`](docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md)

状态：开发中（Fenix Loop）。
