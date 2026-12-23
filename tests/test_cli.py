"""CLI 骨架：status 各形态、not_configured 退出码 2、模式强制、JSON 输出契约。"""

from __future__ import annotations

import json
from pathlib import Path

from tests.cli_runner import run_fob


def _init_disk(tmp_path: Path, files: dict[str, str] | None = None) -> Path:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    r = run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    assert r.returncode == 0, r.stderr
    for rel, content in (files or {}).items():
        p = mount / "fenix-obsidian" / "vaults" / "fenix" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return mount


def test_status_local_disk_ok(iso_home: Path, tmp_path: Path) -> None:
    mount = _init_disk(tmp_path)
    r = run_fob(["status"], home=iso_home, vault_path=mount)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["mode"] == "local"
    assert data["disk"] == "ok"
    assert data["root"] == str(mount / "fenix-obsidian")
    assert data["vault"] == "fenix"
    assert isinstance(data["pending_changes"], int)


def test_status_not_configured_exit_2(iso_home: Path) -> None:
    r = run_fob(["status"], home=iso_home)
    assert r.returncode == 2
    data = json.loads(r.stdout)
    assert data["error"]["code"] == "not_configured"


def test_search_not_configured_exit_2_no_results(iso_home: Path) -> None:
    # search 在检索管线（任务组 5）落地；此处验证未知命令的退出码非 0
    r = run_fob(["search", "x"], home=iso_home)
    assert r.returncode != 0


def test_status_disk_missing_exit_0(iso_home: Path, tmp_path: Path) -> None:
    gone = tmp_path / "gone-usb"
    gone.mkdir()
    r = run_fob(["status"], home=iso_home, vault_path=gone)
    # 配置了路径但标记缺失 → disk missing，退出码 0
    data = json.loads(r.stdout)
    assert r.returncode == 0
    assert data["disk"] == "missing"
    assert data["mode"] == "local"
    assert data["ok"] is False
    assert data["hint"]


def test_mode_force_remote_without_config(iso_home: Path) -> None:
    r = run_fob(["--remote", "status"], home=iso_home)
    assert r.returncode == 2
    data = json.loads(r.stdout)
    assert data["error"]["code"] == "not_configured"


def test_mode_force_local_missing_disk(iso_home: Path, tmp_path: Path) -> None:
    gone = tmp_path / "gone-usb"
    gone.mkdir()
    r = run_fob(["--local", "status"], home=iso_home, vault_path=gone)
    data = json.loads(r.stdout)
    assert r.returncode == 0
    assert data["mode"] == "local"
    assert data["disk"] == "missing"


def test_version_flag(iso_home: Path) -> None:
    r = run_fob(["--version"], home=iso_home)
    assert r.returncode == 0
    assert "fob" in r.stdout


def test_text_output(iso_home: Path, tmp_path: Path) -> None:
    mount = _init_disk(tmp_path)
    r = run_fob(["--text", "status"], home=iso_home, vault_path=mount)
    assert r.returncode == 0
    assert "disk:" in r.stdout
    assert "{" not in r.stdout.split("disk:")[0][:5]


def test_unknown_command_exit_nonzero(iso_home: Path) -> None:
    r = run_fob(["frobnicate"], home=iso_home)
    assert r.returncode != 0
