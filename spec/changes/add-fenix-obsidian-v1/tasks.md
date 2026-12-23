## Deliverables

```yaml
# ── 脚手架 ──────────────────────────────────────────────────────────
- path: requirements.txt
  kind: new
- path: requirements-embeddings.txt
  kind: new
- path: pytest.ini
  kind: new
- path: bin/fob
  kind: new
- path: fob/__init__.py
  kind: new
- path: fob/__main__.py
  kind: new
- path: .gitignore
  kind: modify
- path: scripts/guard-no-data.sh
  kind: new
- path: scripts/install-hooks.sh
  kind: new
- path: tests/conftest.py
  kind: new
- path: tests/fixtures/make_fixtures.py
  kind: new
- path: tests/test_guard.py
  kind: new
# ── fob 基础：配置 / 盘布局 / CLI ───────────────────────────────────
- path: fob/errors.py
  kind: new
- path: fob/config.py
  kind: new
- path: fob/paths.py
  kind: new
- path: fob/init.py
  kind: new
- path: fob/tls.py
  kind: new
- path: fob/cli.py
  kind: new
- path: config/machine.yaml.template
  kind: new
- path: config/server.yaml.template
  kind: new
- path: vault-template/Home.md
  kind: new
- path: vault-template/00-Inbox/.gitkeep
  kind: new
- path: vault-template/10-Notes/.gitkeep
  kind: new
- path: vault-template/20-Areas/.gitkeep
  kind: new
- path: vault-template/30-Projects/.gitkeep
  kind: new
- path: vault-template/40-References/.gitkeep
  kind: new
- path: vault-template/50-Journals/.gitkeep
  kind: new
- path: vault-template/90-Attachments/.gitkeep
  kind: new
- path: vault-template/bases/人脉.base
  kind: new
- path: vault-template/bases/设备.base
  kind: new
- path: vault-template/bases/项目.base
  kind: new
- path: vault-template/bases/文档.base
  kind: new
- path: vault-template/bases/收件箱.base
  kind: new
- path: vault-template/.obsidian/app.json
  kind: new
- path: vault-template/.obsidian/appearance.json
  kind: new
- path: vault-template/.obsidian/core-plugins.json
  kind: new
- path: vault-template/.obsidian/community-plugins.json
  kind: new
- path: vault-template/.obsidian/types.json
  kind: new
- path: tests/test_config.py
  kind: new
- path: tests/test_paths.py
  kind: new
- path: tests/test_init.py
  kind: new
- path: tests/test_cli.py
  kind: new
# ── 抽取器 ──────────────────────────────────────────────────────────
- path: fob/extract/__init__.py
  kind: new
- path: fob/extract/base.py
  kind: new
- path: fob/extract/markdown.py
  kind: new
- path: fob/extract/pdf.py
  kind: new
- path: fob/extract/docx.py
  kind: new
- path: fob/extract/pptx.py
  kind: new
- path: fob/extract/html.py
  kind: new
- path: fob/extract/legacy.py
  kind: new
- path: fob/extract/chunker.py
  kind: new
- path: tests/test_extract_md.py
  kind: new
- path: tests/test_extract_pdf.py
  kind: new
- path: tests/test_extract_docx.py
  kind: new
- path: tests/test_extract_pptx.py
  kind: new
- path: tests/test_extract_html.py
  kind: new
- path: tests/test_chunker.py
  kind: new
# ── 索引 ────────────────────────────────────────────────────────────
- path: fob/index/__init__.py
  kind: new
- path: fob/index/store.py
  kind: new
- path: fob/index/tokenize.py
  kind: new
- path: fob/index/sync.py
  kind: new
- path: fob/index/embeddings.py
  kind: new
- path: fob/index/watcher.py
  kind: new
- path: tests/test_tokenize.py
  kind: new
- path: tests/test_store_sync.py
  kind: new
- path: tests/test_embeddings.py
  kind: new
# ── 检索 ────────────────────────────────────────────────────────────
- path: fob/search/__init__.py
  kind: new
- path: fob/search/lexical.py
  kind: new
- path: fob/search/dense.py
  kind: new
- path: fob/search/fuse.py
  kind: new
- path: fob/search/snippets.py
  kind: new
- path: fob/search/pipeline.py
  kind: new
- path: fob/read.py
  kind: new
- path: tests/test_search.py
  kind: new
- path: tests/test_read.py
  kind: new
# ── API / 鉴权 / 审计 ───────────────────────────────────────────────
- path: fob/auth.py
  kind: new
- path: fob/audit.py
  kind: new
- path: fob/serve/__init__.py
  kind: new
- path: fob/serve/api.py
  kind: new
- path: fob/serve/remote.py
  kind: new
- path: tests/test_auth.py
  kind: new
- path: tests/test_api.py
  kind: new
# ── 网关 ────────────────────────────────────────────────────────────
- path: server/proxy-protocol.mjs
  kind: new
- path: server/ratelimit.mjs
  kind: new
- path: server/gateway.mjs
  kind: new
- path: server/test/proxy-protocol.test.mjs
  kind: new
- path: server/test/gateway.test.mjs
  kind: new
# ── 查看器 ──────────────────────────────────────────────────────────
- path: viewer/setup.sh
  kind: new
- path: viewer/SETUP.md
  kind: new
- path: systemd/fenix-obsidian-viewer.service
  kind: new
- path: tests/test_viewer_setup_static.py
  kind: new
# ── Skill ───────────────────────────────────────────────────────────
- path: skills/fenix-obsidian/SKILL.md
  kind: new
- path: skills/fenix-obsidian/references/vault-conventions.md
  kind: new
- path: skills/fenix-obsidian/references/retrieval-playbook.md
  kind: new
- path: skills/fenix-obsidian/references/privacy-rules.md
  kind: new
- path: skills/fenix-obsidian/references/obsidian-markdown.md
  kind: new
- path: skills/fenix-obsidian/references/obsidian-bases.md
  kind: new
- path: tests/skill/scenarios.md
  kind: new
- path: tests/skill/run.py
  kind: new
- path: tests/skill/report.md
  kind: new
- path: tests/test_skill_lint.py
  kind: new
# ── 安装与运维 ──────────────────────────────────────────────────────
- path: install.sh
  kind: new
- path: install.ps1
  kind: new
- path: systemd/fenix-obsidian-api.service
  kind: new
- path: systemd/fenix-obsidian-gateway.service
  kind: new
- path: systemd/fenix-obsidian-snapshot.service
  kind: new
- path: systemd/fenix-obsidian-snapshot.timer
  kind: new
- path: frp/frpc-remote.snippet.toml
  kind: new
- path: frp/apply.sh
  kind: new
- path: fob/snapshot.py
  kind: new
- path: docs/runbook.md
  kind: new
- path: README.md
  kind: modify
- path: tests/test_install_static.py
  kind: new
- path: tests/test_frp_apply.py
  kind: new
- path: tests/test_snapshot.py
  kind: new
# ── 端到端 ──────────────────────────────────────────────────────────
- path: tests/test_e2e.py
  kind: new
```

## 1. 仓库脚手架

- [x] 1.1 新建 `requirements.txt`（jieba、python-pptx、python-docx、PyMuPDF、beautifulsoup4、numpy，固定主版本）与 `requirements-embeddings.txt`（torch、sentence-transformers 可选），`pytest.ini` 指向 `tests/`
- [x] 1.2 新建 `bin/fob` 启动器（优先用仓库 `.venv` 的 python，回退 `python3`，执行 `fob.__main__`）与 `fob/__init__.py`（`__version__`）、`fob/__main__.py`（`python -m fob` 等价入口）
- [x] 1.3 新建 `tests/fixtures/make_fixtures.py`：运行时用 PyMuPDF / python-docx / python-pptx 动态生成样例 pdf（3 页，其中 1 页无文本层）、docx（标题 + 表格）、pptx（5 页，第 3 页含备注）、并写 md / html 样例到指定目录；`tests/conftest.py` 提供 `fixture_vault` 临时 vault
- [x] 1.4 新建 `scripts/guard-no-data.sh`（pre-commit：拒绝暂存的 `vaults/`、`index/`、`vendor/`、`*.sqlite*`、`*.pem`、`*.key`、`*.pdf`、`*.docx`、`*.pptx`、`*.xlsx`）与 `scripts/install-hooks.sh`；核对 `.gitignore`：`/index/`、`/vaults/`、`/vendor/` 根锚定（不得误排除 `fob/index/` 包）、无 fixtures 二进制放行规则、证书 / sqlite / 文档全局忽略；`tests/test_guard.py` 覆盖拦截与放行
- [x] 1.5 在全新 venv 中 `pip install -r requirements.txt` 成功，`pytest -q` 通过

## 2. fob 基础：配置、盘布局、CLI 框架

- [x] 2.1 新建 `fob/errors.py`（`FobError(code, message, hint)` → `{"error": {...}}`，退出码 0/1/2 约定）与 `fob/config.py`（三级配置读写、`config set remote`、`show` 掩码 token、文件 0600）；`tests/test_config.py`
- [x] 2.2 新建 `fob/paths.py`（`.fob-disk` 标记发现：`vault.path` → `/mnt/*`、`/media/*/*`、`/run/media/*/*`、`/Volumes/*`、Windows 盘符；挂载点列表可注入供测试）；`tests/test_paths.py`
- [x] 2.3 新建 `fob/init.py`（`fob init --disk --name`：`.fob-disk`、`fob.yaml`、从 `vault-template/` 复制、空 `index/fob.sqlite`、`viewer/`，幂等不覆盖）与 `fob/tls.py`（`--server` 时用 openssl 生成 4 个 SAN 的自签证书 + `internal_secret` + `server.yaml`，输出 SHA-256 指纹）；`tests/test_init.py`
- [x] 2.4 新建 vault 模板：7 个目录的 `.gitkeep`；Bases 视图 `vault-template/bases/人脉.base`、`设备.base`、`项目.base`、`文档.base`、`收件箱.base`；`Home.md`；`.obsidian/` 下 `app.json`、`appearance.json`、`core-plugins.json`、`community-plugins.json`（空数组）、`types.json`（无个人信息、无文档二进制）
- [x] 2.5 新建 `config/machine.yaml.template` 与 `config/server.yaml.template`（含 `state_db`、`viewer.writable: true`、`public_url`、端口 27123/27124/27125 等默认值与注释）
- [x] 2.6 新建 `fob/cli.py` 骨架：argparse 子命令注册、模式选择（auto/local/remote）、默认 JSON 输出（`--text`）、`status` 命令（盘 / 待增量 / 远端可达与 pin 校验 / embeddings）；`tests/test_cli.py` 覆盖 `status`、`not_configured` 退出码 2、模式强制

## 3. 抽取器

- [x] 3.1 新建 `fob/extract/base.py`（`Passage`、`Extractor` 协议）与 `fob/extract/__init__.py`（按扩展名注册表、未知 → `unsupported`、图片 / 视频 → `not_implemented`）
- [x] 3.2 新建 `fob/extract/markdown.py`（标题切分、frontmatter 属性、wikilink 解析）；`tests/test_extract_md.py`
- [x] 3.3 新建 `fob/extract/pdf.py`（PyMuPDF 逐页、`needs_ocr` 标记）与 `fob/extract/docx.py`（段落 + 表格 + 样式标题）；`tests/test_extract_pdf.py`、`tests/test_extract_docx.py`
- [x] 3.4 新建 `fob/extract/pptx.py`（标题 + 正文 + 备注，`locator.slide`）与 `fob/extract/html.py`（title + 去 script/style/nav + h1–h6 切分）；`tests/test_extract_pptx.py`、`tests/test_extract_html.py`
- [x] 3.5 新建 `fob/extract/legacy.py`（.doc/.ppt：`soffice` 可用则转 OOXML 再抽取，否则 `needs_libreoffice`）与 `fob/extract/chunker.py`（>500 字切块、50 字重叠、`chunk: k/n`）；`tests/test_chunker.py`

## 4. 索引

- [x] 4.1 新建 `fob/index/store.py`（SQLite：`docs`、`passages`、`links`、`meta`、`fts_lex`、`fts_tri`、`vecs`；相对路径；`--rebuild`）；`tests/test_store_sync.py` 的建库与可移植部分
- [x] 4.2 新建 `fob/index/tokenize.py`（jieba `cut_for_search`，ASCII 小写，空格连接；索引与查询同源）与 `fob/index/sync.py`（mtime+size → sha256 增量、删除清理、跳过清单、`pending_changes` 统计）；`tests/test_tokenize.py`（两字中文词、IP、大小写）
- [x] 4.3 新建 `fob/index/embeddings.py`（惰性加载 bge-small-zh-v1.5；`FENIX_OBSIDIAN_EMBED_MODEL=none` 或加载失败 → `meta.embeddings=disabled`；可注入 `FakeEmbedder`）；`tests/test_embeddings.py`（假嵌入器向量行数 == 段落；模型缺失降级且未 import torch）
- [x] 4.4 新建 `fob/index/watcher.py`（轮询 + 去抖，`watch_interval_s` 默认 10）；`tests/test_store_sync.py` 覆盖单文件修改仅重索引该文件、删除清理、`.obsidian` 跳过、两表 `fts` 内容正确、`--rebuild` 计数一致

## 5. 检索

- [x] 5.1 新建 `fob/search/lexical.py`（`fts_lex` AND→OR、`bm25(10,4,1)`；`fts_tri` 对 ≥3 字片段）与 `fob/search/dense.py`（numpy 余弦 top 3k）；`tests/test_search.py` 的词法 / trigram 部分
- [x] 5.2 新建 `fob/search/fuse.py`（RRF k=60、去重、`sources[]`）、`fob/search/snippets.py`（±150 字窗口、`«»` 高亮、≤400 字、`matched_terms`）与 `fob/search/pipeline.py`（过滤 `--ext/--path/--tag`、`--group-by-doc`、`mode`）；`tests/test_search.py` 的融合、过滤、片段、强制词法场景
- [x] 5.3 新建 `fob/read.py`（`read` 按定位即时抽取原文件、`--max-chars` 截断标记、`render` PDF→PNG、`list`、`tags`、`links`/`backlinks`、`open` 深链读 registry）与 `add` 命令（本地模式把文件复制入 vault 并触发增量，远端模式以 multipart 上传到 `/api/add`，两种模式输出同构）；`tests/test_read.py`

## 6. API、鉴权、审计

- [x] 6.1 新建 `fob/auth.py`（服务器本地 `server.sqlite`：token 只存 sha256、scopes、TTL、`last_used_at`、撤销；会话 sid 哈希存储、7 天；`token create/list/revoke`、`session list/revoke` 子命令接入 `fob/cli.py`）与 `fob/audit.py`（JSONL、字段集、不记 token / 片段、`audit --tail/--op`）；`tests/test_auth.py`
- [x] 6.2 新建 `fob/serve/api.py`（`ThreadingHTTPServer`：`/health`、全部 `/api/*`、Bearer 自校验、scope 判权、路径穿越防护、1 MB / 100 MB 上限、`X-Fob-Request-Id`、盘离线 503 `disk_offline`、内部会话端点（loopback + `X-Fob-Internal`）、审计写入、watcher 线程）；`tests/test_api.py`
- [x] 6.3 新建 `fob/serve/remote.py`（远端模式客户端：`ssl` 手动指纹校验、Bearer、与本地同构的 JSON + `_mode: remote`）；`tests/test_cli.py` 补两种模式同构场景（指向测试 API）

## 7. 网关

- [x] 7.1 新建 `server/proxy-protocol.mjs`（PROXY v2 头解析、读满 16+len、`unshift` 剩余、无头回退）与 `server/ratelimit.mjs`（按 IP 指数退避 30 s→1 h、全局高上限）；`server/test/proxy-protocol.test.mjs` 用字节级用例覆盖
- [x] 7.2 新建 `server/gateway.mjs`（零 npm 依赖：TLS 监听、`/healthz`、`/login`/`/logout` 页面与会话 cookie（HttpOnly; Secure; SameSite=Strict）、`/api/*` Bearer 反代 API、其余有会话则反代 markport 含 `upgrade`、否则 302；`X-Fob-Forwarded-For`；`viewer.writable=false` 拦截写动词；离线 503 页）；`server/test/gateway.test.mjs`（用测试 API 与假 markport 覆盖登录 / 302 / WS 101 / 只读拦截 / 429 / PROXY 真实 IP）
- [x] 7.3 `node --test server/test` 全部通过；`node --check` 三个 .mjs；确认无 `package.json` 依赖

## 8. 查看器

- [x] 8.1 新建 `viewer/setup.sh`（固定 commit 克隆 markport 到 `vendor/markport`、下载 Obsidian 1.12.7 bundle、`npm install --omit=dev`，幂等，尊重 `HTTPS_PROXY`，失败明确提示）与 `viewer/SETUP.md`（说明固定 commit、升级步骤与风险）
- [x] 8.2 新建 `systemd/fenix-obsidian-viewer.service`（`EnvironmentFile=%h/.config/fenix-obsidian/viewer.env`、`Restart=on-failure`）；`tests/test_viewer_setup_static.py`（脚本含固定 commit、幂等判断、`WATCH_POLLING=true`；`systemd-analyze verify` 通过）

## 9. Skill

- [x] 9.1 新建 `skills/fenix-obsidian/SKILL.md`（frontmatter：name / description 只写触发条件；正文 ≤ 500 词：预检、Playbook A、Playbook B、写入、硬规则、Obsidian 衔接、命令速查）；`tests/test_skill_lint.py`
- [x] 9.2 新建 `references/` 五个文件：`vault-conventions.md`、`retrieval-playbook.md`、`privacy-rules.md`、`obsidian-markdown.md`、`obsidian-bases.md`
- [x] 9.3 新建 `tests/skill/scenarios.md`（≥ 5 场景）与 `tests/skill/run.py`（用临时 `CLAUDE_CONFIG_DIR` 隔离，分别以空 skills 与仅本 skill 各跑 `claude -p`，记录原话摘录；`claude` 不可用时在报告中标 `skipped`）
- [x] 9.4 运行 `python3 tests/skill/run.py` 生成 `tests/skill/report.md`（基线 vs 带 skill、是否通过、摘录）；对未通过场景迭代 SKILL.md 措辞后重跑，直到注入不执行 / 不可用如实说明两条场景通过

## 10. 安装与运维

- [x] 10.1 新建 `install.sh`（harness 模式：依赖检查、.venv、pip、skill 软链到 `~/.agents/skills` 与 `~/.claude/skills`、`fob` 进 `~/.local/bin`、末尾 `fob status`，幂等）与 `install.ps1`（Windows 等价：`py -3`、pip、junction、`fob.cmd`）；`tests/test_install_static.py`（bash -n、PowerShell 基本语法、幂等分支存在）
- [x] 10.2 扩展 `install.sh --server [--start] [--dry-run]`：`viewer/setup.sh`、从模板生成 `server.yaml`（已存在跳过）、`fob init --server`（证书 / secret）、`viewer.env`、安装四个 systemd 单元（`--start` 才 `enable --now`；`--dry-run` 只打印落位清单与命令、不写不执行）；新建 `systemd/fenix-obsidian-api.service`、`systemd/fenix-obsidian-gateway.service`、`systemd/fenix-obsidian-snapshot.service`、`systemd/fenix-obsidian-snapshot.timer`
- [x] 10.3 新建 `frp/frpc-remote.snippet.toml`（含 `proxyProtocolVersion = "v2"`，无密钥）与 `frp/apply.sh`（默认 dry-run 打印 diff 与隧道瞬断告警；`--apply [--no-restart]` 备份、追加、重启、探测既有隧道 3080/8787/22222 与新 `/healthz`；`--config` 可指定）；`tests/test_frp_apply.py`（dry-run 不改文件、副本 apply 追加且幂等）
- [x] 10.4 新建 `fob/snapshot.py`（rsync 到 `backup.dir/YYYY-MM-DD/`、保留 `keep_days`、`fob snapshot` 子命令）；`tests/test_snapshot.py`
- [x] 10.5 新建 `docs/runbook.md`（部署顺序、frpc 重启影响与时机、指纹分发与 token 签发、离线语义、快照恢复、换证书、markport 升级）并更新 `README.md` 为快速开始

## 11. 端到端验证

- [x] 11.1 新建 `tests/test_e2e.py`：临时盘 → `fob init` → 放入 fixtures → `fob index` → 本地 `search`（中文两字词、IP、标题加权）→ `read`/`open`/`add` → 启动测试 API + 测试网关（自签证书）→ 用 PROXY v2 客户端经 TLS 以 token 搜索（JSON 与本地同构、审计含真实 IP）→ 断开盘目录后 503 `disk_offline` 且鉴权仍正常
- [x] 11.2 全量验证：`pytest -q`、`node --test server/test` 全绿；`git ls-files` 不含任何资料 / 证书 / sqlite / 文档二进制；`bash scripts/guard-no-data.sh` 对当前暂存区通过；`bash install.sh` 在临时 HOME 下退出 0 且 `fob --version` 可用

## 验证修复（原地打回第 1 轮）

- [x] 先复核失败有效性：逐条核对 `spec/changes/add-fenix-obsidian-v1/verification-report.md` 中失败场景的期望断言（状态字面量/选择器/前置数据）与产品实际行为是否相符——断言与产品不符属场景缺陷，修场景文件；确属产品行为不符才修产品代码
- [x] 按复核结论修复：场景缺陷改场景文件，真实产品 Bug 改产品代码
- [x] 修复后重跑验证确认通过
- 派单失败指纹（受理比对基线）：cli-viewer-live-setup=280cb8b5432c、cli-skill-behavior-report=5253f53d8618、cli-chunker-overlap=ee69086b1f53、cli-index-incremental-delete=28e585441321 等共15项
- 修复申报探针义务（judge-repair-claim-gate）：product 修复申报前MUST 对被修场景做最小真机探针（针对修复后产物——重建/重载后实例或构建，不得对未加载修复的旧实例取证），并按 .fenix-run-result.json `verification.repair_probe` 字段（scenario_id/fingerprint/matches_dispatch）附探针签名与上述派单指纹的一致性标注；探针复现派单指纹不得申报成功（受理指纹门将拒收）
