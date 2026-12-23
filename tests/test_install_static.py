"""install.sh / install.ps1 静态检查：bash -n、PowerShell 语法（可用时）、幂等分支。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALL_SH = REPO_ROOT / "install.sh"
INSTALL_PS1 = REPO_ROOT / "install.ps1"


def test_install_sh_bash_syntax() -> None:
    r = subprocess.run(["bash", "-n", str(INSTALL_SH)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_install_sh_idempotent_branches() -> None:
    text = INSTALL_SH.read_text(encoding="utf-8")
    # venv / 依赖幂等
    assert ".venv" in text and "已存在，跳过创建" in text
    assert ".fob-deps-ok" in text and "跳过 pip install" in text
    # 软链幂等（指向本仓库则跳过）
    assert "readlink" in text and "已安装" in text
    # 非 本仓库软链不覆盖
    assert "不覆盖" in text
    # 末尾 status 不影响退出码
    assert "status --text" in text and "exit 0" in text


def test_install_sh_server_and_dry_run() -> None:
    text = INSTALL_SH.read_text(encoding="utf-8")
    for flag in ("--server", "--start", "--dry-run"):
        assert flag in text
    assert "viewer/setup.sh" in text
    assert "server.yaml.template" in text and "已存在，跳过" in text
    assert "init --server" in text
    assert "viewer.env" in text and "WATCH_POLLING=true" in text
    assert "fenix-obsidian-api.service" in text
    assert "fenix-obsidian-gateway.service" in text
    assert "fenix-obsidian-viewer.service" in text
    assert "fenix-obsidian-snapshot.service" in text and "fenix-obsidian-snapshot.timer" in text
    assert "[dry-run]" in text, "--dry-run 只打印不执行"


def test_install_ps1_structure() -> None:
    text = INSTALL_PS1.read_text(encoding="utf-8")
    assert "$ErrorActionPreference" in text
    assert "py -3" in text or '"py"' in text
    assert "-m venv" in text
    assert ".fob-deps-ok" in text, "依赖幂等标记"
    assert "Junction" in text, "Windows junction 装 skill"
    assert ".agents\\skills" in text and ".claude\\skills" in text
    assert "fob.cmd" in text


def test_install_ps1_syntax_with_pwsh_if_available() -> None:
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if pwsh is None:
        return  # 本机无 PowerShell：结构性检查已覆盖（CI/Windows 环境可跑完整解析）
    r = subprocess.run(
        [pwsh, "-NoProfile", "-Command",
         f"$err=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
         f"'{INSTALL_PS1}', [ref]$null, [ref]$err); if ($err) {{ $err | ForEach-Object {{ $_.Message }}; exit 1 }} else {{ exit 0 }}"],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_runbook_covers_key_topics() -> None:
    text = (REPO_ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
    for key in ("frpc", "指纹", "token", "离线", "快照", "证书"):
        assert key in text, f"runbook 缺少关键主题：{key}"


def test_readme_quickstart() -> None:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "install.sh" in text and "fob status" in text and "fob search" in text
