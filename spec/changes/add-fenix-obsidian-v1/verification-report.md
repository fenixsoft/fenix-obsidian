# 验证报告：add-fenix-obsidian-v1

> ⚠️ 本报告由框架于 2026-12-24T01:51:23Z 自动合成（裁决 Agent 未写报告，已由框架合成），内容为结构化验证产物（report.json / .fenix-run-result.json）的忠实渲染。
> 报告时效标记（判定本报告是否属上一轮）：合成源轮次指纹：report.json@2026-12-24T01:51:23.485595+00:00+run-result@mtime1798077083852743272

## 结论：✅ 通过（verified）

**状态：verified — 47/47 场景通过，0 失败，0 错误（全部场景通过）**

全绿快道: 47/47 场景通过、0 失败 0 警告——无分类对象，跳过 judge 机械 verified

| 指标 | 数量 |
| --- | --- |
| 通过 | 47 |
| 失败 | 0 |
| 错误 | 0 |
| 产品 Bug | 0 |
| 本链增量 Token（输入） | 45.74M |
| 本链增量 Token（输出） | 0.73M |


## 场景结果

| 场景 | 描述 | 状态 | 失败断言 | 分类 |
| --- | --- | --- | --- | --- |
| cli-venv-bootstrap | 验证准备：在验证树根创建 .venv 并安装 requirements.txt（jieba、python-pptx、python-docx、PyMuPDF、beautifulsoup4、numpy 固定主版本），`bash bin/fob --version` 输出合法版本 JSON，证明启动器优先用仓库 .venv 回退 python3 的链路可用（出处：specs/install-and-ops「依赖清单与测试可运行」；tasks 1.1/1.2/1.5）。环境依赖（pypi 可达性）；无 fallback——pip 安装失败按环境问题升级 | pass | 0/2 | - |
| cli-vault-template-integrity | Vault 模板完整性：git 跟踪的 vault-template/ 含 00-Inbox…50-Journals、90-Attachments 七目录、bases/ 五个 .base、Home.md、.obsidian/ 五个 json（community-plugins.json 为空数组），且无任何 .pdf/.docx/.pptx/.xlsx/.html 二进制（出处：specs/fob-cli「Vault 模板」Scenario；tasks 2.4） | pass | 0/3 | - |
| cli-viewer-static-contract | 查看器静态契约：viewer/setup.sh 含固定 commit 克隆、Obsidian 1.12.7 版本参数、npm install --omit=dev、WATCH_POLLING、幂等判断与 HTTPS_PROXY 传递；viewer/SETUP.md 存在；systemd/fenix-obsidian-viewer.service 含 EnvironmentFile=%h/.config/fenix-obsidian/viewer.env、WorkingDirectory 指向 markport server 目录、ExecStart node index.js、Restart=on-failure，systemd-analyze verify 退出 0；vendor/ 被 git 忽略且仓库无 markport 代码（出处：specs/obsidian-viewer「markport 安装脚本」「systemd 单元」两 Scenario；tasks 8.1/8.2） | pass | 0/7 | - |
| cli-viewer-live-setup | 查看器安装落位（真实安装）：bash viewer/setup.sh 在有网络与 Node 24 的宿主上（宿主对 github 大文件直连不可靠，经 HTTPS_PROXY=http://127.0.0.1:20122 代理，与 setup.sh 自身降级指引一致）克隆 markport 固定 commit 到 vendor/markport、下载 Obsidian 1.12.7 bundle、npm install --omit=dev，vendor/markport/src/runtime-server/server/node_modules 与 vendor/obsidian-mobile 存在；再次执行退出 0 且不重复下载（幂等）（出处：specs/obsidian-viewer「markport 安装脚本」Scenario「安装落位」；tasks 8.1）。环境依赖（github 克隆、Obsidian 官方下载与 npm registry 可达性，脚本尊重 HTTPS_PROXY）；无 fallback——网络不可达按环境问题升级 | pass | 0/5 | - |
| cli-skill-lint-references | SKILL.md 形态与参考文件：frontmatter name=fenix-obsidian、description 以 Use when 开头且不超过 1024 字符、正文不超过 500 词且依次含预检/Playbook A/Playbook B/写入/硬规则/Obsidian 衔接/命令速查；references/ 五个文件齐全且非空（出处：specs/agent-skill「SKILL.md 形态」Scenario「静态检查」「参考文件」Scenario「文件齐全」；tasks 9.1/9.2） | pass | 0/3 | - |
| cli-frp-apply-idempotent | frp 片段与应用脚本：frpc-remote.snippet.toml 含 name=fenix-obsidian、type=tcp、localPort=remotePort=27123、transport.useEncryption/useCompression、proxyProtocolVersion=v2 且不含密钥；apply.sh 对配置副本 dry-run 不改文件且输出 diff 与「重启将瞬断所有隧道」告警；--apply --no-restart 把片段追加到副本末尾、再次执行不重复追加（出处：specs/install-and-ops「frp 片段与应用脚本」两 Scenario；tasks 10.3；自动化不执行真 --apply） | pass | 0/5 | - |
| cli-guard-no-data-hooks | 防资料入库守卫：scratch git 仓库暂存 vaults/x/y.md 与 index/fob.sqlite 后运行 scripts/guard-no-data.sh 退出非 0 并列出两个路径；干净暂存（仅普通 md）时退出 0；scripts/install-hooks.sh 把守卫装进其所属仓库（REPO_ROOT 经 git rev-parse --git-path hooks 解析）的 .git/hooks/pre-commit；验证树 git ls-files 无任何 pdf/docx/pptx/xlsx/sqlite/pem/key 资料或证书（出处：specs/install-and-ops「防资料入库守卫」Scenario「拦截假资料」；tasks 1.4/10；11.2 的 git ls-files 检查） | pass | 0/5 | - |
| cli-testsuite-node-green | 网关测试与零依赖：node --test server/test 全部通过（PROXY v2 字节级用例、网关登录/302/WS 101/只读拦截/429/真实 IP）；node --check 三个 .mjs 通过；仓库无依赖 npm 包的 package.json（零 npm 依赖边界）（出处：specs/tls-gateway「PROXY protocol v2 解析」；specs/install-and-ops「依赖清单与测试可运行」；tasks 7.3/11.2） | pass | 0/5 | - |
| cli-fixtures-generate | 运行时夹具生成：tests/fixtures/make_fixtures.py 可运行并产出样例 pdf（3 页其中 1 页无文本层）、docx（标题+表格）、pptx（5 页第 3 页含备注）、md、html；产物经 python 校验页数/页文本（出处：tasks 1.3「动态生成样例文件」；specs/content-extraction「PDF 抽取」「PPTX 抽取」Scenario）。按 make_fixtures.py 仓库契约以位置参数指定输出根，产物落在 vault 结构子目录（40-References/、10-Notes/）并按结构化路径校验页数/页文本；脚本不可用时内联生成同构夹具并在输出留痕 | pass | 0/2 | - |
| cli-init-disk-idempotent | 盘级布局与 fob init：空目录上 `fob init --disk --name` 退出 0 并产出 .fob-disk、fob.yaml、vaults/fenix/Home.md、index/fob.sqlite（schema 已建）、viewer/，JSON 输出 ok/root/vault；写入用户笔记后重复 init，笔记逐字节不变且仍退出 0（幂等不覆盖）（出处：specs/fob-cli「盘级布局与 fob init」两 Scenario；tasks 2.3） | pass | 0/13 | - |
| cli-config-status-contracts | 三级配置与 status 契约：config set remote 一条命令写入 url/token/pin 三项且 config.yaml 权限 0600，config show 对 token 掩码不少于 60% 字符；vault.path 指向不存在目录时 status 输出 disk=missing、ok=false、hint 且退出码 0；远端 pin 与证书不符时 status 输出 remote=pin_mismatch、ok=false（出处：specs/fob-cli「三级配置」「fob status / fob doctor」两 Scenario；tasks 2.1/2.6） | pass | 0/9 | - |
| cli-init-server-certs | 服务器初始化与自签证书：scratch HOME 下 fob init --server 产出 tls 证书/私钥、server.yaml 与 internal_secret，输出 SHA-256 指纹；openssl x509 检查 SAN 含 home.icyfenix.cn、server.icyfenix.cn、127.0.0.1、localhost 四项且有效期 10 年；文件权限 0600（出处：specs/tls-gateway「TLS 终结」；specs/auth-and-audit「凭据与秘密处理」；tasks 2.3） | pass | 0/7 | - |
| cli-skill-behavior-report | Skill 行为测试报告：运行 .venv/bin/python tests/skill/run.py 生成 tests/skill/report.md，基线 vs 带 skill 对照、含原话摘录，注入不执行与不可用如实说明两条关键场景在报告中给出结论；tests/skill/scenarios.md 场景数不少于 5（出处：specs/agent-skill「行为测试（基线 vs 带 skill）」Scenario「注入不执行」「不可用如实说明」；tasks 9.3/9.4）。环境依赖（claude CLI 与模型凭据可用；claude 不可用时按规格在报告中如实标 skipped）；无 fallback | pass | 0/4 | - |
| cli-install-harness-skill-links | harness 安装幂等与 skill 软链：scratch HOME 连续两次 bash install.sh 均退出 0，fob --version 输出版本号，第二次不重复安装依赖并输出已安装/跳过标记；~/.agents/skills/fenix-obsidian 与 ~/.claude/skills/fenix-obsidian 均软链到本仓库且经软链可读 SKILL.md；fob 启动器进入 scratch HOME 的 .local/bin（出处：specs/agent-skill「安装到各 harness」Scenario「幂等安装」；specs/install-and-ops「harness 安装（install.sh / install.ps1）」Scenario「安装两次」；tasks 10.1） | pass | 0/7 | - |
| cli-install-server-dryrun | 服务器安装 dry-run：bash install.sh --server --dry-run 退出 0，输出将落位的文件清单（server.yaml、viewer.env、证书、systemd 四单元）与将执行的命令（viewer/setup.sh、fob init --server），但不写任何文件（scratch HOME 的 .config/fenix-obsidian 与 .local/share/fenix-obsidian 不出现）、不执行任何命令（vendor/ 不出现）（出处：specs/install-and-ops「服务器安装（install.sh --server）」Scenario「只安装不启动」；tasks 10.2） | pass | 0/6 | - |
| cli-testsuite-fresh-venv-pytest | 干净环境可装可测：全新 venv（系统 python3 -m venv，独立于验证树 .venv）pip install -r requirements.txt 成功后 pytest -q 全部通过（需要真实模型的测试自动 skip）（出处：specs/install-and-ops「依赖清单与测试可运行」Scenario「干净环境可装可测」；tasks 1.5/11.2）。环境依赖（pypi 可达性）；无 fallback | pass | 0/3 | - |
| cli-fixture-vault-index | 建库与相对路径：最小 vault（md/pdf/docx/pptx/html 各一份）index 后 docs 恰 5 行、passages 非空、docs/passages/fts_lex/fts_tri/vecs/meta/links 表齐全、任意表无以 / 开头的路径且不含旧盘绝对路径；语义 vault（6 md + 4 二进制）index 后 10 个 relpath 全部 status=ok，fts_tri 原文含 RTX4090、fts_lex 含 nas 词元（出处：specs/vault-indexing「SQLite 索引存储」两 Scenario；tasks 4.1） | pass | 0/6 | - |
| cli-snapshot-rotate | 快照与轮换：server.yaml 配置 backup.dir=verifyart/snapshots（隔离宿主 /backup）后，夹具盘上连续执行 fob snapshot 两次（幂等重跑），当日 YYYY-MM-DD 快照目录存在；把快照父目录下一个旧目录 mtime 设为 30 天前再执行 snapshot，旧目录被删除（保留 keep_days 轮换）（出处：specs/install-and-ops「快照」Scenario「快照与轮换」；tasks 10.4） | pass | 0/5 | - |
| cli-discovery-local-and-not-configured | 盘自动发现与如实报错：config vault.path 指向含 .fob-disk 的夹具盘时 status 输出 mode=local 且 root 指向该目录；全新 HOME 无标记无远端时 fob search 退出码 2 并输出 not_configured 错误 JSON、无任何搜索结果（出处：specs/fob-cli「跨平台盘自动发现」两 Scenario；tasks 2.2/2.6） | pass | 0/5 | - |
| cli-sync-boundary-needs-index | 有界增量同步边界：索引建立后新增 1 个文件，search --no-sync 查不到新词、去掉 --no-sync 自动同步后命中（前后对比）；再新增 300 个文件后 search 输出 needs_index 错误（hint: fob index）且退出码 1（出处：specs/fob-cli「本地搜索前的有界增量同步」两 Scenario；tasks 4.2） | pass | 0/5 | - |
| cli-extract-md-frontmatter-wikilinks | Markdown 抽取：read 按标题链返回正文段（heading_path 正确），frontmatter 以 locator=frontmatter 单独成段且 tags=[服务器]；links 命令解析 [[NAS\|家里 NAS]] 与 [[项目/凤凰架构#部署]]，目标含 NAS 与 项目/凤凰架构（出处：specs/content-extraction「Markdown 抽取」两 Scenario；specs/hybrid-retrieval「列表、标签、链接」；tasks 3.2/5.3） | pass | 0/4 | - |
| cli-extract-pdf-pages-ocr | PDF 抽取：read --page 2 返回第 2 页文本、locator.page=2、truncated=false；索引库中该 pdf 恰 3 个段落、locator.page 为 1/2/3，无文本层页（第 3 页）段落 text 为空的 needs_ocr 占位（出处：specs/content-extraction「PDF 抽取」两 Scenario；tasks 3.3） | pass | 0/4 | - |
| cli-extract-docx-pptx | DOCX 与 PPTX 抽取：read docx 返回含 2×2 表格四个单元格文本的段落与 Heading1 标题段；read pptx --slide 3 返回第 3 页文本且含备注内容，locator.slide 正确（出处：specs/content-extraction「DOCX 抽取」「PPTX 抽取」Scenario；tasks 3.3/3.4） | pass | 0/4 | - |
| cli-extract-html-script-stripped | HTML 抽取：read html 返回 title 与 h1 正文，段落文本不含 script 内容标记串，heading_path 以 h1 文本开头（出处：specs/content-extraction「HTML 抽取」Scenario；tasks 3.4） | pass | 0/2 | - |
| cli-extract-unsupported-legacy | 未知类型与旧格式兜底：私有盘副本加入 .zip/.jpg/.doc 后 fob index 整体退出 0，三者文档状态分别为 unsupported / not_implemented / needs_libreoffice（本机无 soffice），其余文件仍 status=ok 不被中断（出处：specs/content-extraction「按扩展名注册的抽取器」「旧格式 .doc / .ppt 的可选兜底」Scenario；tasks 3.1/3.5；本机 PATH 无 soffice 已实测） | pass | 0/3 | - |
| cli-chunker-overlap | 长段切块：1200 字段落切成 3 块，locator.chunk 形如 1/3、2/3、3/3，第 2 块开头 50 字等于第 1 块结尾 50 字（重叠 50 字），不足 500 字的段落保持一块（出处：specs/content-extraction「段落切块」Scenario；tasks 3.5） | pass | 0/2 | - |
| cli-index-portable-copy | 索引可移植：盘目录整体复制到另一路径后无需重建直接 search 命中（relpath 相对、不含旧盘路径前缀）（出处：specs/vault-indexing「SQLite 索引存储」Scenario「索引可移植」） | pass | 0/3 | - |
| cli-index-incremental-delete | 增量同步与删除清理：修改 1 个文件后仅该文档 indexed_at 改变、其余不变；删除 1 个已索引文件后 docs/passages/links/两 fts 表均无该 relpath 记录且 search 查不到其内容（出处：specs/vault-indexing「增量同步」两 Scenario；tasks 4.2/4.4） | pass | 0/4 | - |
| cli-index-skip-hidden-rebuild | 跳过清单与全量重建：vault 的 .obsidian/app.json 不入 docs；--rebuild 后 docs 与 passages 行数与重建前一致（出处：specs/vault-indexing「扫描跳过清单」「全量重建」Scenario；tasks 4.4） | pass | 0/4 | - |
| cli-embeddings-degraded-lexical | 向量降级：FENIX_OBSIDIAN_EMBED_MODEL=none 下重建索引成功，meta.embeddings=disabled、vecs 无向量行，search 返回 mode_used=lexical 且纯词法工作（出处：specs/vault-indexing「可降级的本地向量」Scenario「模型不可用时降级」；tasks 4.3） | pass | 0/3 | - |
| cli-search-lex-title-weight | jieba 词法检索：查询两字中文词「账号」命中含“管理员账号”的段落（trigram 做不到的两字词由 fts_lex 覆盖）；标题含 NAS 的文档排名在仅正文含 NAS 的文档之前（bm25 列权重 10/4/1）（出处：specs/vault-indexing「jieba 词法索引（fts_lex）」两 Scenario；tasks 4.2/5.1） | pass | 0/3 | - |
| cli-search-trigram-fusion | trigram 与多路融合：查询 192.168.1.10 与 4090（库中为 RTX4090）均命中且 sources 含 tri；查询 NAS IP 时标题含 NAS 的 md 与正文含该 IP 的 pdf 同时出现，sources 分别含 lex 与 tri（出处：specs/vault-indexing「trigram 子串索引（fts_tri）」；specs/hybrid-retrieval「混合检索管线」Scenario「多路融合」；tasks 5.1/5.2） | pass | 0/4 | - |
| cli-search-filters-mode | 过滤与强制词法：--ext pdf 时所有 hit 的 ext 均为 pdf；--limit 2 时 hits 不超过 2 条；向量禁用（默认环境）下 --mode lexical 输出 mode_used=lexical 且 sources 不含 vec（出处：specs/hybrid-retrieval「过滤与分组」「混合检索管线」Scenario「强制词法」；tasks 5.2） | pass | 0/4 | - |
| cli-search-snippet-window | 片段与高亮：命中 1200 字长段中部关键词时 snippet 长度不超过 400、命中词以«»包裹、matched_terms 非空；无 --full 时 hit 不含完整 text 字段，--full 时附完整段落文本（出处：specs/hybrid-retrieval「片段与高亮」Scenario；tasks 5.2） | pass | 0/3 | - |
| cli-read-render-locators | 按定位读取与渲染：read pdf --page 2、read md --section 部署（返回该标题下、下一同级或更高级标题前内容）、--max-chars 截断返回 truncated=true 与 next_locator；render pdf --page 1 产出合法 PNG（文件头 89 50 4E 47）且宽不小于 1000 像素（出处：specs/hybrid-retrieval「按定位读取原文（read）」「页面渲染（render）」Scenario；tasks 5.3） | pass | 0/4 | - |
| cli-tags-list-backlinks | 列表、标签与链接：tags 统计 frontmatter tags 与正文 #行内标签；list 支持 --ext 与 --sort；backlinks B.md 结果含 A.md（A 中含 [[B]]）；links A.md 输出其 wikilink 目标（出处：specs/hybrid-retrieval「列表、标签、链接」Scenario「反向链接」；tasks 5.3） | pass | 0/5 | - |
| cli-open-deeplink | 查看器深链：本地模式 fob open 40-References/演示文档.pdf --page 3 输出 url 以 http://127.0.0.1:27125/vault/ 开头、路径以 40-References/演示文档.pdf 结尾，且含非空 vault_id（出处：specs/hybrid-retrieval「查看器深链（open）」Scenario「本地深链」；tasks 5.3） | pass | 0/2 | - |
| cli-api-auth-token-lifecycle | API 鉴权与 token 生命周期（fob serve 起真实 API）：无 Authorization 调 /api/search 得 401 unauthorized；仅 search scope 的 token 调 /api/read 得 403 forbidden；有效 token search 200；token create 输出完整 token 与可粘贴的 config set remote 行、token list 含名称与 scopes 但不含完整 token、revoke 后原 token 调用得 401（撤销即时生效）（出处：specs/query-api「API 端点与 Bearer 鉴权」两 Scenario；specs/auth-and-audit「设备 token 生命周期」两 Scenario；tasks 6.1/6.2）。整段服务编排于步骤内后台启动并收割，resource_group 互斥防端口冲突 | pass | 0/8 | - |
| cli-api-parity-audit | API 响应同构与审计：POST /api/search 与本地 fob search 对同一查询的 JSON 键集合一致（服务端不输出 _mode）；审计当日 JSONL 新增 op=search 行、arg 含查询词、全文不含 token 字符串与任何返回片段文本，fob audit --tail/--op 可读（出处：specs/query-api「响应与 CLI 同构」；specs/auth-and-audit「审计日志」Scenario「审计可读且不泄密」；specs/query-api「审计写入」Scenario「搜索留痕」；tasks 6.1/6.2） | pass | 0/6 | - |
| cli-api-offline-oversize | 盘离线语义与请求上限：/health 恒 200；.fob-disk 移走后 /api/search 503 disk_offline（hint 提示盘未插）、/api/status 200 且 disk=missing、有效/无效 token 调 /api/status 分别 200/401（鉴权不依赖盘）；恢复 .fob-disk 后查询恢复；2 MB JSON 请求体得 413，响应头含 X-Fob-Request-Id（出处：specs/query-api「盘离线语义」「请求大小与幂等保护」Scenario；specs/auth-and-audit「鉴权状态存服务器本地」Scenario「盘离线不影响鉴权」；tasks 6.2） | pass | 0/10 | - |
| cli-api-internal-session | 网关会话内部端点：POST /api/auth/session 用有效 token 创建会话得 sid 与 expires_at、GET 校验 200（含 principal/scopes）、DELETE 撤销 204、再校验 404；缺 X-Fob-Internal 头或非 loopback 信任头时被拒（非 2xx）（出处：specs/query-api「供网关调用的会话内部端点」Scenario「创建 / 校验 / 撤销」；tasks 6.2） | pass | 0/7 | - |
| cli-watcher-live-reindex | 服务端 watcher 自动索引：fob serve 运行中向 vault 新增含关键词文件，不超过 2 个轮询周期（默认 watch_interval_s=10）内 API search 命中该文件（出处：specs/vault-indexing「服务端 watcher」Scenario「新文件自动可查」；tasks 4.4/6.2） | pass | 0/3 | - |
| cli-gateway-login-cookie | 网关 TLS 与登录会话（假 markport + 真网关 + 真 API）：curl --cacert https://127.0.0.1:27123/healthz 得 200 {ok:true}；未登录访问 / 302 到 /login；错误 token POST /login 得 401；有效 token 登录下发 HttpOnly+Secure+SameSite=Strict 会话 cookie，带 cookie 访问 / 得 200 且响应体为 markport 应用壳（假 markport 输出 <div id="app"> 标志）（出处：specs/tls-gateway「TLS 终结」Scenario「TLS 握手」「登录 / 登出 / 会话 cookie」Scenario「登录后可访问」；tasks 7.2） | pass | 0/9 | - |
| cli-gateway-readonly-offline | 网关写策略与离线页：viewer.writable=false 时已登录会话 PUT /api/fs/write 得 403、GET /api/fs/read 200、POST /api/vaults/open 始终放行；API 报告盘离线时已登录访问 /vault/<id>/x 得 503 且 HTML 含“资料库离线”字样，/healthz 仍 200（出处：specs/tls-gateway「写策略」Scenario「只读模式拦截写」「资料库离线页」Scenario「离线页」；tasks 7.2） | pass | 0/10 | - |
| cli-gateway-proxy-v2-realip | PROXY v2 真实来源 IP：测试客户端先发 PROXY v2 头（源地址 203.0.113.5）再完成 TLS 握手请求，经网关转发的 X-Fob-Forwarded-For 为 203.0.113.5（假 markport 回显该头）；直接 TLS 连接（无 PROXY 头）时来源回退 127.0.0.1；网关覆盖写入、不透传客户端伪造的同名头（出处：specs/tls-gateway「PROXY protocol v2 解析」两 Scenario；tasks 7.1/7.2） | pass | 0/6 | - |
| cli-gateway-ratelimit-session-kick | 防爆破与会话踢下线：同一来源 1 分钟内连续 11 次错误 token 登录，第 11 次起得 429 rate_limited（含 retry_after_s），另一来源（PROXY v2 伪造不同 IP）同时请求仍为正常 401 不被连带；登录所得会话经 fob session revoke 撤销后 30 秒内原 cookie 访问 / 被重定向 /login（出处：specs/auth-and-audit「防爆破」「浏览器会话」Scenario「踢下线」；tasks 7.1/7.2/6.1） | pass | 0/6 | - |
| cli-e2e-remote-capstone | 端到端远端闭环：私有盘副本 init→放入夹具→index→本地 search 命中后，scratch HOME 经 fob init --server 取指纹、token create，起真实 API+网关（假 markport），fob config set remote 固定指纹后 fob --remote search 与本地 search JSON 键集合同构（仅 _mode/took_ms 例外）；断开盘目录后远端 search 报 disk_offline（退出码 1）而 fob --remote status 鉴权仍正常（出处：tasks 11.1 端到端链路；specs/fob-cli「本地 / 远端模式与输出契约」Scenario「两种模式输出同构」；specs/query-api「盘离线语义」） | pass | 0/8 | - |

## 本轮场景集变更

场景集与持久化集一致，无变更。

