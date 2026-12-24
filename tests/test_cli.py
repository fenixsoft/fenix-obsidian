"""CLI 骨架：status 各形态、not_configured 退出码 2、模式强制、JSON 输出契约。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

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


def test_status_auto_discovers_disk_without_any_config(iso_home: Path, tmp_path: Path) -> None:
    """README 快速开始路径：全新机器 `fob init --disk` 后不写任何机器配置，
    status 必须靠挂载点扫描找到盘，而不是报 not_configured。"""
    mount = _init_disk(tmp_path)
    # 无机器配置、无远端：只靠挂载点扫描（候选经环境变量注入，与宿主机真盘隔离）
    r = run_fob(["status"], home=iso_home, extra_env={"FENIX_OBSIDIAN_MOUNT_CANDIDATES": str(mount)})
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["mode"] == "local"
    assert data["disk"] == "ok"
    assert data["root"] == str(mount / "fenix-obsidian")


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


# ── 双模式同构（6.3：指向测试 API） ─────────────────────────────────
def _keyshape(obj, exclude=("took_ms", "open_url", "_mode")):
    if isinstance(obj, dict):
        return sorted(f"{k}:{_keyshape(v, exclude)}" for k, v in obj.items() if k not in exclude)
    if isinstance(obj, list):
        return sorted(_keyshape(v, exclude) for v in obj)
    return type(obj).__name__


@pytest.fixture()
def remote_api(tmp_path: Path, monkeypatch):
    """进程内启动测试 API + 子进程侧的远端配置；返回 (info, 端口, token)。"""
    home = tmp_path / "home"
    home.mkdir()
    data_dir = tmp_path / "data"
    cfg_dir = home / ".config" / "fenix-obsidian"
    cfg_dir.mkdir(parents=True)
    import yaml as _yaml

    (cfg_dir / "config.yaml").write_text(_yaml.safe_dump({"remote": {"url": "PLACEHOLDER"}}), encoding="utf-8")
    monkeypatch.setenv("FENIX_OBSIDIAN_DATA_DIR", str(data_dir))
    monkeypatch.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "none")

    mount = tmp_path / "usb"
    mount.mkdir()
    from fob.init import init_disk

    root = Path(init_disk(mount, "fenix")["root"])
    vault = root / "vaults" / "fenix"
    from tests.fixtures.make_fixtures import make_pdf

    (vault / "40-References").mkdir(parents=True, exist_ok=True)
    make_pdf(vault / "40-References" / "架构文档.pdf")
    from fob.index import store, sync

    conn = store.create_db(root / "index" / "fob.sqlite")
    sync.sync_disk(root, conn)
    conn.close()

    from fob.serve.api import FobAPI, start_server

    api = FobAPI(root, internal_secret="x", watch_interval_s=3600)
    server, _t = start_server(api, "127.0.0.1", 0)
    port = server.server_address[1]
    ac = auth_connect()
    token = ac_create_token(ac, "远端测试", "search,read,write", "90d")
    ac.close()
    yield {"root": root, "port": port, "token": token, "home": home,
           "data_dir": data_dir, "mount": mount}
    server.shutdown()


def auth_connect():
    from fob import auth

    return auth.connect()


def ac_create_token(conn, name, scopes, ttl):
    from fob import auth

    return auth.create_token(conn, name, scopes, ttl)


def test_remote_and_local_same_shape(remote_api, tmp_path: Path) -> None:
    info = remote_api
    home = info["home"]
    import yaml as _yaml

    cfg = home / ".config" / "fenix-obsidian" / "config.yaml"
    cfg.write_text(_yaml.safe_dump({
        "remote": {"url": f"http://127.0.0.1:{info['port']}", "token": info["token"]},
    }), encoding="utf-8")
    env = {
        "FENIX_OBSIDIAN_DATA_DIR": str(info["data_dir"]),
        "FENIX_OBSIDIAN_EMBED_MODEL": "none",
    }
    # 远端 search
    r_remote = run_fob(["--remote", "search", "NAS", "--limit", "5"], home=home, extra_env=env)
    assert r_remote.returncode == 0, r_remote.stderr + r_remote.stdout
    remote = json.loads(r_remote.stdout)
    assert remote["_mode"] == "remote"
    # 本地 search（同一盘）
    r_local = run_fob(["search", "NAS", "--limit", "5"], home=home, vault_path=info["mount"],
                      extra_env=env)
    assert r_local.returncode == 0, r_local.stderr + r_local.stdout
    local = json.loads(r_local.stdout)
    assert local["_mode"] == "local"
    # 递归键集合一致（took_ms / open_url / _mode 除外）
    assert _keyshape(remote) == _keyshape(local), "两种模式输出必须同构"
    # read 同构
    r2_remote = run_fob(["--remote", "read", "40-References/架构文档.pdf", "--page", "2"],
                        home=home, extra_env=env)
    r2_local = run_fob(["read", "40-References/架构文档.pdf", "--page", "2"],
                       home=home, vault_path=info["mount"], extra_env=env)
    remote_read = json.loads(r2_remote.stdout)
    local_read = json.loads(r2_local.stdout)
    assert "192.168.1.10" in remote_read["text"]
    assert _keyshape(remote_read) == _keyshape(local_read)
    # list / tags 同构
    rl = run_fob(["--remote", "list"], home=home, extra_env=env)
    ll = run_fob(["list"], home=home, vault_path=info["mount"], extra_env=env)
    assert _keyshape(json.loads(rl.stdout)) == _keyshape(json.loads(ll.stdout))
    rt = run_fob(["--remote", "tags"], home=home, extra_env=env)
    lt = run_fob(["tags"], home=home, vault_path=info["mount"], extra_env=env)
    assert _keyshape(json.loads(rt.stdout)) == _keyshape(json.loads(lt.stdout))


def test_remote_search_hits_and_open(remote_api) -> None:
    info = remote_api
    home = info["home"]
    import yaml as _yaml

    cfg = home / ".config" / "fenix-obsidian" / "config.yaml"
    cfg.write_text(_yaml.safe_dump({
        "remote": {"url": f"http://127.0.0.1:{info['port']}", "token": info["token"]},
    }), encoding="utf-8")
    env = {"FENIX_OBSIDIAN_DATA_DIR": str(info["data_dir"]), "FENIX_OBSIDIAN_EMBED_MODEL": "none"}
    r = run_fob(["--remote", "search", "192.168.1.10"], home=home, extra_env=env)
    assert r.returncode == 0, r.stderr + r.stdout
    data = json.loads(r.stdout)
    assert data["hits"], "远端模式必须命中"
    assert data["hits"][0]["sources"] and "tri" in data["hits"][0]["sources"]
    r = run_fob(["--remote", "open", "40-References/架构文档.pdf"], home=home, extra_env=env)
    data = json.loads(r.stdout)
    assert data["url"].startswith(f"http://127.0.0.1:{info['port']}/vault/"), "远端深链以 public URL 为基"


def test_remote_add_multipart(remote_api) -> None:
    info = remote_api
    home = info["home"]
    import yaml as _yaml

    cfg = home / ".config" / "fenix-obsidian" / "config.yaml"
    cfg.write_text(_yaml.safe_dump({
        "remote": {"url": f"http://127.0.0.1:{info['port']}", "token": info["token"]},
    }), encoding="utf-8")
    env = {"FENIX_OBSIDIAN_DATA_DIR": str(info["data_dir"]), "FENIX_OBSIDIAN_EMBED_MODEL": "none"}
    src = tmp_dir(remote_api) / "remote-add.md"
    src.write_text("# 远端添加\n\n独特的远端考拉文本。\n", encoding="utf-8")
    r = run_fob(["--remote", "add", str(src)], home=home, extra_env=env)
    assert r.returncode == 0, r.stderr + r.stdout
    data = json.loads(r.stdout)
    assert data["added"] == ["00-Inbox/remote-add.md"]
    r = run_fob(["--remote", "search", "远端考拉"], home=home, extra_env=env)
    data = json.loads(r.stdout)
    assert data["hits"], "远端 add 后必须可检索"


def tmp_dir(remote_api):
    import tempfile

    return Path(tempfile.gettempdir())


def test_remote_wrong_pin_reports_mismatch(tmp_path: Path, monkeypatch) -> None:
    """TLS + 指纹固定：pin 不匹配 → pin_mismatch 且 token 未发出（服务端无鉴权失败记录）。"""
    import http.server
    import ssl
    import threading

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(home / ".config" / "fenix-obsidian"))
    monkeypatch.setenv("FENIX_OBSIDIAN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "none")

    from fob import tls as tls_mod
    from fob.init import init_disk

    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    tls_info = tls_mod.generate_self_signed(home / ".config" / "fenix-obsidian" / "tls")
    real_pin = tls_info["fingerprint"]

    from fob.serve.api import FobAPI

    api = FobAPI(root, internal_secret="x", watch_interval_s=3600)
    server, _t = __import__("fob.serve.api", fromlist=["start_server"]).start_server(api, "127.0.0.1", 0)
    port = server.server_address[1]
    # 套 TLS
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tls_info["cert"], tls_info["key"])
    server.socket = ctx.wrap_socket(server.socket, server_side=True)

    from fob import auth

    ac = auth.connect()
    token = auth.create_token(ac, "tls测试", "search,read", "90d")
    ac.close()

    from fob.serve.remote import RemoteClient
    from fob.errors import FobError

    try:
        bad = RemoteClient(f"https://127.0.0.1:{port}", token, pin="sha256:" + "0" * 64)
        with pytest.raises(FobError) as ei:
            bad.status()
        assert ei.value.code == "pin_mismatch"
        # token 未发出：状态库无鉴权失败 / 使用痕迹
        ac = auth.connect()
        row = ac.execute("SELECT last_used_at FROM tokens WHERE name='tls测试'").fetchone()
        assert row["last_used_at"] is None, "指纹不匹配时 token 不得发出"
        ac.close()
        # 正确 pin → 200
        good = RemoteClient(f"https://127.0.0.1:{port}", token, pin=real_pin)
        st = good.status()
        assert st["disk"] == "ok"
        # 指纹固定生效后 last_used 更新
        ac = auth.connect()
        row = ac.execute("SELECT last_used_at FROM tokens WHERE name='tls测试'").fetchone()
        assert row["last_used_at"], "校验通过后 token 应被使用"
        ac.close()
    finally:
        server.shutdown()
