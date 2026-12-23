"""fob init：盘初始化、幂等不覆盖、服务器证书与配置。"""

from __future__ import annotations

import json
import stat
import subprocess
from pathlib import Path

from tests.cli_runner import run_fob


def _init_disk(tmp_path: Path, name: str = "fenix"):
    mount = tmp_path / "usb"
    mount.mkdir()
    r = run_fob(["init", "--disk", str(mount), "--name", name], home=tmp_path / "home")
    return mount, r


def test_init_on_empty_mount(tmp_path: Path) -> None:
    mount, r = _init_disk(tmp_path)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    root = mount / "fenix-obsidian"
    assert data["ok"] is True
    assert data["root"] == str(root)
    assert data["vault"] == "fenix"
    assert (root / ".fob-disk").is_file()
    assert (root / "fob.yaml").is_file()
    assert (root / "vaults" / "fenix" / "Home.md").is_file()
    assert (root / "index" / "fob.sqlite").is_file()
    assert (root / "viewer").is_dir()
    # schema 已建：直接打开应能查到 docs 表
    import sqlite3

    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    conn.close()
    for t in ("docs", "passages", "links", "meta", "fts_lex", "fts_tri", "vecs"):
        assert t in names, f"缺表 {t}"


def test_init_idempotent_never_overwrites(tmp_path: Path) -> None:
    mount, r1 = _init_disk(tmp_path)
    assert r1.returncode == 0
    note = mount / "fenix-obsidian" / "vaults" / "fenix" / "00-Inbox" / "笔记.md"
    note.write_text("不要覆盖我", encoding="utf-8")
    before = note.read_bytes()
    r2 = run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=tmp_path / "home")
    assert r2.returncode == 0, r2.stderr
    assert note.read_bytes() == before, "已有资料被覆盖"
    # 模板文件也不被覆盖
    home_md = mount / "fenix-obsidian" / "vaults" / "fenix" / "Home.md"
    home_md.write_text("customized", encoding="utf-8")
    r3 = run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=tmp_path / "home")
    assert r3.returncode == 0
    assert home_md.read_text(encoding="utf-8") == "customized"


def test_init_server_cert_and_secret(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    r = run_fob(["init", "--server"], home=home)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["fingerprint"].startswith("sha256:")
    cert = Path(data["cert"])
    key = Path(data["key"])
    assert cert.is_file() and key.is_file()
    assert stat.S_IMODE(key.stat().st_mode) == 0o600
    # SAN 包含 4 个地址
    out = subprocess.run(
        ["openssl", "x509", "-in", str(cert), "-noout", "-text"],
        capture_output=True, text=True, timeout=30,
    ).stdout
    for san in ("home.icyfenix.cn", "server.icyfenix.cn", "127.0.0.1", "localhost"):
        assert san in out, f"证书缺少 SAN {san}"
    # server.yaml 与 internal_secret
    server_yaml = home / ".config" / "fenix-obsidian" / "server.yaml"
    assert server_yaml.is_file()
    assert stat.S_IMODE(server_yaml.stat().st_mode) == 0o600
    import yaml

    cfg = yaml.safe_load(server_yaml.read_text(encoding="utf-8"))
    assert cfg.get("internal_secret")
    assert cfg.get("viewer", {}).get("writable") is True
    secret_file = home / ".config" / "fenix-obsidian" / "internal_secret"
    assert secret_file.is_file()
    assert stat.S_IMODE(secret_file.stat().st_mode) == 0o600


def test_init_server_idempotent(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    r1 = json.loads(run_fob(["init", "--server"], home=home).stdout)
    r2 = json.loads(run_fob(["init", "--server"], home=home).stdout)
    assert r1["fingerprint"] == r2["fingerprint"], "重复 init 不应重新生成证书"
    assert r2["created"]["tls"] is False
    assert r2["created"]["server_yaml"] is False
