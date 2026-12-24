# 安装与运维

<!-- knowledge: capability=install-and-ops rev=1
     sources=spec/changes/add-fenix-obsidian-v1 -->

harness / 服务器两级安装脚本、systemd 单元、frp 隧道应用、每日快照与防资料入库守卫——部署与日常运维面；一切影响系统的动作默认 dry-run，真应用由人工触发。

## 规则

- harness 安装：`install.sh` 检查 `python3 ≥ 3.10`，创建 `.venv` 并 `pip install -r requirements.txt`（或 `--user`），把 `bin/fob` 软链到 `~/.local/bin/fob`（不在 PATH 时提示），安装 skill 软链，末尾执行 `fob status`；幂等。`install.ps1` 在 Windows 等价实现（`py -3`、`pip`、junction、`%USERPROFILE%\.local\bin\fob.cmd`）。
- 服务器安装：`install.sh --server [--start]` 运行 `viewer/setup.sh`；从 `config/server.yaml.template` 生成 `~/.config/fenix-obsidian/server.yaml`（已存在则跳过）；`fob init --server` 生成自签证书与 `internal_secret`；安装 `systemd/fenix-obsidian-{api,viewer,gateway}.service` 与快照 service/timer——`--start` 才 `enable --now`，默认只安装并打印下一步。`--dry-run` 只打印将落位的文件、单元与将执行的命令，不写任何文件、不执行任何命令。
- frp 片段与应用：`frp/frpc-remote.snippet.toml` 含 `name = "fenix-obsidian"`、`type = "tcp"`、`localPort = remotePort = 27123`、`transport.useEncryption/useCompression = true`、`proxyProtocolVersion = "v2"`，不含任何密钥。`frp/apply.sh` 默认 **dry-run**（打印将追加的 diff 与「重启将瞬断所有隧道」告警）；`--apply` 时备份配置、片段缺失则追加（不重复追加）、`systemctl restart frpc@remote`，随后探测既有隧道（3080 / 8787 / 22222）与新隧道 `/healthz` 并逐条打印结果。任何自动化流程不得执行 `--apply`。
- 快照：`fob snapshot` 用 rsync 把 `<盘>/fenix-obsidian/` 同步到 `backup.dir/YYYY-MM-DD/`（硬链接式增量可选），删除超过 `keep_days`（默认 14）的快照；`systemd/fenix-obsidian-snapshot.timer` 每日触发。
- 防资料入库守卫：`scripts/guard-no-data.sh` 可作为 pre-commit 钩子，拒绝暂存区中路径命中 `vaults/`、`index/`、`vendor/`、`*.sqlite*`、`*.pem`、`*.key`、`*.pdf`、`*.docx`、`*.pptx`、`*.xlsx` 的文件，退出非 0 并列出路径；`scripts/install-hooks.sh` 装进 `.git/hooks/pre-commit`。
- 依赖与测试可运行：`requirements.txt` 固定主版本范围（jieba、python-pptx、python-docx、PyMuPDF、beautifulsoup4、numpy），可选向量依赖单独放 `requirements-embeddings.txt`（torch / sentence-transformers）；`pytest.ini` 配 `tests/`，`server/test/*.test.mjs` 用 `node --test` 运行；干净 venv 装依赖后测试全部通过（需模型的自动 skip）。
- 运维手册 `docs/runbook.md` 覆盖：服务器部署顺序、frpc 重启的影响与时机确认、证书指纹分发与 token 签发步骤、盘离线语义、快照恢复、换正式证书的方法、markport 升级步骤。`README.md` 面向使用者快速开始（装 skill、`fob init`、`fob search`）。

## 代码锚点

- 主实现：`install.sh`、`install.ps1`、`frp/apply.sh`、`frp/frpc-remote.snippet.toml`、`fob/snapshot.py`、`scripts/guard-no-data.sh`
- 单源符号：`frp/apply.sh`（隧道应用的 dry-run / `--apply` 唯一入口）
- 消费方：`systemd/`（api / viewer / gateway service 与 snapshot service/timer）、`config/server.yaml.template`
- 守卫测试：`tests/test_install_static.py`、`tests/test_frp_apply.py`、`tests/test_snapshot.py`、`tests/test_guard.py`
- 配套文档：`docs/runbook.md`、`README.md`

## 溯源

- 2026-12-24 add-fenix-obsidian-v1（spec/changes/add-fenix-obsidian-v1/）：新增能力页，收录两级安装、frp 应用、快照轮换与防资料入库守卫规则。
