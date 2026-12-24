"""三级配置：机器级读写、0600 权限、token 掩码、盘级配置。"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import yaml

from tests.cli_runner import run_fob


def test_set_remote_writes_three_keys_with_0600(iso_home: Path) -> None:
    r = run_fob(
        [
            "config", "set", "remote",
            "--url", "https://home.icyfenix.cn:27123",
            "--token", "fob_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v",
            "--pin", "sha256:00aa",
        ],
        home=iso_home,
    )
    assert r.returncode == 0, r.stderr
    cfg_path = iso_home / ".config" / "fenix-obsidian" / "config.yaml"
    assert cfg_path.is_file()
    mode = stat.S_IMODE(cfg_path.stat().st_mode)
    assert mode == 0o600, f"config.yaml 权限应为 0600，实际 {oct(mode)}"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    assert cfg["remote"]["url"] == "https://home.icyfenix.cn:27123"
    assert cfg["remote"]["pin"] == "sha256:00aa"
    assert cfg["remote"]["token"].startswith("fob_")


def test_config_show_masks_token(iso_home: Path) -> None:
    token = "fob_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v"
    run_fob(
        ["config", "set", "remote", "--url", "https://x.example", "--token", token],
        home=iso_home,
    )
    r = run_fob(["config", "show"], home=iso_home)
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert token not in out, "完整 token 不得出现在 config show 输出"
    import json

    data = json.loads(out)
    shown = data["remote"]["token"]
    visible = sum(1 for a, b in zip(shown, token) if a == b)
    masked_ratio = 1 - visible / len(token)
    assert masked_ratio >= 0.6, f"掩码比例不足 60%：{shown}"


def test_machine_config_roundtrip_and_disk_defaults(iso_home: Path) -> None:
    r = run_fob(["config", "set", "mode", "remote"], home=iso_home)
    assert r.returncode == 0
    r = run_fob(["config", "show"], home=iso_home)
    import json

    assert json.loads(r.stdout)["mode"] == "remote"


def test_credentials_file_permissions_0600(iso_home: Path, monkeypatch) -> None:
    from fob import config

    # 进程内调用走 Path.home()：不隔离 HOME 会整文件覆盖开发者的真实机器配置
    monkeypatch.setenv("HOME", str(iso_home))
    cfg = config.load_machine()
    cfg["remote"] = {"url": "https://x", "token": "fob_secret"}
    p = config.save_machine(cfg)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    # 目录也应收敛为 0700
    assert stat.S_IMODE(p.parent.stat().st_mode) == 0o700


def test_disk_config_defaults(tmp_path: Path) -> None:
    from fob import config

    root = tmp_path / "fenix-obsidian"
    root.mkdir()
    cfg = config.load_disk(root)
    assert cfg["index"]["chunk_chars"] == 500
    assert cfg["index"]["overlap"] == 50
    assert cfg["index"]["embeddings"]["model"] == "BAAI/bge-small-zh-v1.5"
