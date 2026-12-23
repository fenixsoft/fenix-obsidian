"""viewer/setup.sh 静态检查与 systemd 单元校验（systemd-analyze verify）。"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETUP = REPO_ROOT / "viewer" / "setup.sh"
UNIT = REPO_ROOT / "systemd" / "fenix-obsidian-viewer.service"

MARKPORT_COMMIT = "e321e7c6b7d693a4c56ae9cf2054cf8e61188988"
OBSIDIAN_VERSION = "1.12.7"


def test_setup_script_contains_fixed_commit_and_version() -> None:
    text = SETUP.read_text(encoding="utf-8")
    assert MARKPORT_COMMIT in text, "setup.sh 必须固定 markport commit"
    assert f'--version "{OBSIDIAN_VERSION}"' in text or OBSIDIAN_VERSION in text
    assert "update-obsidian-mobile.js" in text
    assert "patch-obsidian-mobile.js" in text
    assert "npm install --omit=dev" in text


def test_setup_script_is_idempotent() -> None:
    text = SETUP.read_text(encoding="utf-8")
    # 克隆幂等：已存在则 checkout 到固定 commit
    assert "rev-parse HEAD" in text
    assert "checkout" in text
    # bundle 幂等：按版本标记跳过下载
    assert ".obsidian-bundle-$OBSIDIAN_VERSION.done" in text
    assert "已就绪，跳过下载" in text
    assert "set -euo pipefail" in text


def test_setup_script_mentions_watch_polling_and_proxy() -> None:
    text = SETUP.read_text(encoding="utf-8")
    assert "WATCH_POLLING=true" in text, "必须说明 NTFS 轮询要求"
    assert "HTTPS_PROXY" in text, "必须尊重 / 提示代理变量"


def test_setup_script_bash_syntax() -> None:
    r = subprocess.run(["bash", "-n", str(SETUP)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_unit_file_fields() -> None:
    text = UNIT.read_text(encoding="utf-8")
    assert "EnvironmentFile=%h/.config/fenix-obsidian/viewer.env" in text
    assert "Restart=on-failure" in text
    assert "ExecStart=/usr/bin/node index.js" in text
    assert "WATCH_POLLING" in text or "viewer.env" in text


def test_unit_systemd_analyze_verify() -> None:
    """systemd-analyze verify 校验单元；占位仓库根替换为存在的临时目录。"""
    import tempfile

    r = subprocess.run(["which", "systemd-analyze"], capture_output=True, text=True)
    if r.returncode != 0:
        # 无 systemd 的环境跳过
        return
    with tempfile.TemporaryDirectory() as td:
        repo_stub = Path(td) / "repo"
        (repo_stub / "vendor" / "markport" / "src" / "runtime-server" / "server").mkdir(parents=True)
        unit_path = Path(td) / "fenix-obsidian-viewer.service"
        unit_path.write_text(
            UNIT.read_text(encoding="utf-8").replace("__REPO_ROOT__", str(repo_stub)),
            encoding="utf-8",
        )
        # ExecStart 的 /usr/bin/node 在无 node 路径环境可能告警；只看退出码
        proc = subprocess.run(
            ["systemd-analyze", "verify", str(unit_path)],
            capture_output=True,
            text=True,
            timeout=60,
            env={"PATH": "/usr/bin:/bin", "HOME": "/root"},
        )
        assert proc.returncode == 0, f"systemd-analyze verify 失败：{proc.stderr}"
