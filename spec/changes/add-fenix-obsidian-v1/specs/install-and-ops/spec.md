## ADDED Requirements

### Requirement: harness 安装（install.sh / install.ps1）
`install.sh` MUST：检查 `python3 ≥ 3.10`；创建 `.venv` 并 `pip install -r requirements.txt`（或 `--user`）；把 `bin/fob` 启动器软链到 `~/.local/bin/fob`（不在 PATH 时提示）；安装 skill 软链（见 agent-skill）；末尾执行 `fob status`。MUST 幂等。`install.ps1` MUST 在 Windows 上等价实现（`py -3`、`pip`、junction、`%USERPROFILE%\.local\bin\fob.cmd`）。

#### Scenario: 安装两次
- **WHEN** 连续两次执行 `bash install.sh`
- **THEN** 均退出 0，`fob --version` 输出版本号，第二次不重复安装依赖

### Requirement: 服务器安装（install.sh --server）
`install.sh --server [--start]` MUST：运行 `viewer/setup.sh`；从 `config/server.yaml.template` 生成 `~/.config/fenix-obsidian/server.yaml`（已存在则跳过）；`fob init --server` 生成自签证书与 `internal_secret`；安装 `systemd/fenix-obsidian-{api,viewer,gateway}.service` 与快照 service/timer（`--start` 才 `enable --now`，默认只安装并打印下一步）。MUST 支持 `--dry-run`：只打印将落位的文件、单元与将执行的命令，不写任何文件、不执行任何命令。

#### Scenario: 只安装不启动
- **WHEN** 执行 `bash install.sh --server`
- **THEN** 单元文件出现在 `~/.config/systemd/user/` 或打印出的系统路径（以 `--dry-run` 模式校验输出清单），不启动任何服务

### Requirement: frp 片段与应用脚本
`frp/frpc-remote.snippet.toml` MUST 含 `name = "fenix-obsidian"`、`type = "tcp"`、`localPort = remotePort = 27123`、`transport.useEncryption/useCompression = true`、`proxyProtocolVersion = "v2"` 且不含任何密钥。`frp/apply.sh` MUST 默认 **dry-run**：打印将追加的 diff 与"重启将瞬断所有隧道"的告警；`--apply` 时备份配置、若片段缺失则追加、`systemctl restart frpc@remote`，随后探测既有隧道（3080 / 8787 / 22222）与新隧道 `/healthz` 并逐条打印结果。任何自动化流程 MUST NOT 执行 `--apply`。

#### Scenario: dry-run 不改配置
- **WHEN** `bash frp/apply.sh --config /tmp/copy-of-frpc.toml`
- **THEN** 文件未变，stdout 含 diff 与告警

#### Scenario: 对配置副本 apply
- **WHEN** `bash frp/apply.sh --config /tmp/copy-of-frpc.toml --apply --no-restart`
- **THEN** 副本末尾出现片段；再次执行不重复追加

### Requirement: 快照
`fob snapshot` MUST 用 rsync 把 `<盘>/fenix-obsidian/` 同步到 `backup.dir/YYYY-MM-DD/`（硬链接式增量可选），并删除超过 `keep_days`（默认 14）的快照；`systemd/fenix-obsidian-snapshot.timer` MUST 每日触发。

#### Scenario: 快照与轮换
- **WHEN** 连续执行 `fob snapshot` 两次并把 `backup.dir` 下一个旧目录的 mtime 设为 30 天前
- **THEN** 当日快照存在，旧目录被删除

### Requirement: 防资料入库守卫
`scripts/guard-no-data.sh` MUST 可作为 pre-commit 钩子：拒绝暂存区中路径命中 `vaults/`、`index/`、`vendor/`、`*.sqlite*`、`*.pem`、`*.key`、`*.pdf`、`*.docx`、`*.pptx`、`*.xlsx` 的文件，退出非 0 并列出路径。`scripts/install-hooks.sh` 把它装进 `.git/hooks/pre-commit`。

#### Scenario: 拦截假资料
- **WHEN** 暂存 `vaults/x/y.md` 与 `index/fob.sqlite` 后运行守卫
- **THEN** 退出码非 0，输出列出两个路径

### Requirement: 依赖清单与测试可运行
`requirements.txt` MUST 固定主版本范围（jieba、python-pptx、python-docx、PyMuPDF、beautifulsoup4、numpy；`requirements-embeddings.txt` 单独放 torch / sentence-transformers 可选依赖）；`pytest.ini` 配置 `tests/`；`server/test/*.test.mjs` 用 `node --test` 运行。

#### Scenario: 干净环境可装可测
- **WHEN** 在全新 venv 中 `pip install -r requirements.txt && pytest -q`
- **THEN** 安装成功，测试全部通过（需要模型的测试自动 skip）

### Requirement: 运维手册
`docs/runbook.md` MUST 覆盖：服务器部署顺序、frpc 重启的影响与时机确认、证书指纹分发与 token 签发步骤、盘离线语义、快照恢复、换正式证书的方法、markport 升级步骤。`README.md` MUST 更新为面向使用者的快速开始（装 skill、`fob init`、`fob search`）。

#### Scenario: 手册存在且覆盖关键步骤
- **WHEN** 读取 `docs/runbook.md`
- **THEN** 含"frpc"、"指纹"、"token"、"离线"、"快照"、"证书"小节
