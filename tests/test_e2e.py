"""端到端：临时盘 → init → fixtures → index → 本地检索 → read/open/add →
测试 API + 测试网关（自签证书）→ PROXY v2 经 TLS 以 token 搜索（JSON 与本地同构、
审计含真实 IP）→ 断开盘目录后 503 disk_offline 且鉴权仍正常。"""

from __future__ import annotations

import json
import http.client
import os
import ssl
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import pytest
import yaml

from tests.cli_runner import REPO_ROOT, run_fob
from tests.fixtures.make_fixtures import generate_all


@pytest.fixture(scope="module")
def e2e_disk(tmp_path_factory):
    """整轮 e2e 共用的临时盘与 HOME。"""
    base = tmp_path_factory.mktemp("e2e")
    home = base / "home"
    home.mkdir()
    mount = base / "usb"
    mount.mkdir()

    r = run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    assert r.returncode == 0, r.stderr
    root = mount / "fenix-obsidian"
    generate_all(root / "vaults" / "fenix")

    r = run_fob(["index"], home=home, vault_path=mount)
    assert r.returncode == 0, r.stderr
    stats = json.loads(r.stdout)["stats"]
    assert stats["docs"] >= 6

    return {"base": base, "home": home, "mount": mount, "root": root}


def test_e2e_local_search_and_read(e2e_disk) -> None:
    d = e2e_disk
    # 中文两字词
    r = run_fob(["search", "账号"], home=d["home"], vault_path=d["mount"])
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["hits"], "中文两字词必须命中"
    assert data["hits"][0]["relpath"].startswith("40-References/") or "家庭网络" in json.dumps(data, ensure_ascii=False)
    # IP（trigram）
    r = run_fob(["search", "192.168.1.10"], home=d["home"], vault_path=d["mount"])
    hits = json.loads(r.stdout)["hits"]
    assert hits and "tri" in hits[0]["sources"]
    # 标题加权：pdf 的「NAS」页与 md 标题都可命中
    r = run_fob(["search", "NAS", "--limit", "10"], home=d["home"], vault_path=d["mount"])
    assert json.loads(r.stdout)["hits"]
    # read 按定位
    r = run_fob(["read", "40-References/架构文档.pdf", "--page", "2"], home=d["home"], vault_path=d["mount"])
    data = json.loads(r.stdout)
    assert data["locator"]["page"] == 2 and "192.168.1.10" in data["text"]
    # open 深链
    r = run_fob(["open", "40-References/架构文档.pdf"], home=d["home"], vault_path=d["mount"])
    url = json.loads(r.stdout)["url"]
    assert url.startswith("http://127.0.0.1:27125/vault/")
    # add 落库可检索
    src = d["base"] / "incoming.md"
    src.write_text("# 新进资料\n\n蓝鲸考拉独特的入库文本。\n", encoding="utf-8")
    r = run_fob(["add", str(src)], home=d["home"], vault_path=d["mount"])
    assert r.returncode == 0, r.stderr + r.stdout
    r = run_fob(["search", "蓝鲸考拉"], home=d["home"], vault_path=d["mount"])
    assert json.loads(r.stdout)["hits"]


def test_e2e_gateway_tls_proxy_realip_offline(e2e_disk, monkeypatch) -> None:
    d = e2e_disk
    # 隔离数据目录 + 测试 API + 测试网关
    data_dir = d["base"] / "state"
    monkeypatch.setenv("FENIX_OBSIDIAN_DATA_DIR", str(data_dir))
    monkeypatch.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "none")

    # ① fob init --server：自签证书 + secret
    r = run_fob(["init", "--server"], home=d["home"])
    assert r.returncode == 0, r.stderr
    cert_info = json.loads(r.stdout)
    fingerprint = cert_info["fingerprint"]

    import yaml as _yaml

    cfg_dir = d["home"] / ".config" / "fenix-obsidian"
    scfg = _yaml.safe_load((cfg_dir / "server.yaml").read_text(encoding="utf-8"))
    internal_secret = scfg["internal_secret"]

    from fob import auth
    from fob.serve.api import FobAPI, start_server

    api = FobAPI(d["root"], internal_secret=internal_secret, watch_interval_s=3600)
    api_server, _ = start_server(api, "127.0.0.1", 0)
    api_port = api_server.server_address[1]

    # ② 网关：以 server.yaml 起真实 gateway.mjs
    scfg["api"]["port"] = api_port
    scfg["gateway"]["port"] = 0
    scfg["viewer"]["port"] = 59999  # 假 markport 端口（离线测试不依赖）
    gw_cfg = d["base"] / "server-e2e.yaml"
    gw_cfg.write_text(_yaml.safe_dump(scfg, allow_unicode=True), encoding="utf-8")
    gw_env = {
        **os.environ,
        "HOME": str(d["home"]),  # server.yaml 的 ~/ 路径依赖 HOME
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    }
    gw = subprocess.Popen(
        ["node", str(REPO_ROOT / "server" / "gateway.mjs"), "--config", str(gw_cfg)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(REPO_ROOT),
        env=gw_env,
    )
    import re as _re
    import time as _time

    gw_port = None
    gw_lines: list[str] = []
    for _ in range(50):
        line = gw.stdout.readline() if gw.poll() is None else ""
        gw_lines.append(line or "")
        m = _re.search(r'"listening":\s*"127\.0\.0\.1:(\d+)"', line or "")
        if m:
            gw_port = int(m.group(1))
            break
        _time.sleep(0.1)
    assert gw_port, f"网关未在超时内就绪；输出：{''.join(gw_lines)[:800]}"
    _time.sleep(1.0)  # 等网关内部（disk 轮询等）就绪，避免握手竞态

    try:
        # ③ 签发 token（同一状态库）
        ac = auth.connect()
        token = auth.create_token(ac, "e2e设备", "search,read,write", "90d")
        ac.close()

        # ④ PROXY v2 客户端：源 IP 203.0.113.5，先发头再 TLS
        def proxied(path: str, method: str = "GET", token_hdr: str | None = None, body: str = ""):
            import net as _net  # noqa: F401  (占位，真正实现在下方)
        # Python 版 PROXY v2 + TLS：
        import socket

        def proxy_request(path: str, method: str = "GET", use_token: str | None = None,
                          fake_fwd: str | None = None, body: str = "",
                          retries: int = 4) -> tuple[int, str, dict]:
            last_err: Exception | None = None
            for attempt in range(retries + 1):
                try:
                    return _proxy_request_once(path, method, use_token, fake_fwd, body)
                except (TimeoutError, ssl.SSLError, ConnectionResetError, OSError) as e:
                    last_err = e
                    import time as _t
                    _t.sleep(0.5 * (attempt + 1))
            raise last_err  # type: ignore[misc]

        def _proxy_request_once(path: str, method: str = "GET", use_token: str | None = None,
                          fake_fwd: str | None = None, body: str = "") -> tuple[int, str, dict]:
            raw = socket.create_connection(("127.0.0.1", gw_port), timeout=15)
            # PROXY v2 头：INET src 203.0.113.5:40000 → 127.0.0.1:0
            sig = bytes.fromhex("0d0a0d0a000d0a515549540a")
            hdr = bytearray(16)
            hdr[0:12] = sig
            hdr[12] = 0x21  # ver2 cmd PROXY
            hdr[13] = 0x11  # INET STREAM
            hdr[14:16] = (12).to_bytes(2, "big")
            src = bytes([203, 0, 113, 5])
            dst = bytes([127, 0, 0, 1])
            # addr 段恰好 12 字节：src(4) dst(4) srcPort(2) dstPort(2)
            raw.sendall(bytes(hdr) + src + dst + b"\x9c\x40\x00\x00")
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            tls_sock = ctx.wrap_socket(raw, server_hostname="localhost")
            headers = {
                "Host": "localhost",
                "Connection": "close",
            }
            if use_token:
                headers["Authorization"] = f"Bearer {use_token}"
            if fake_fwd:
                headers["X-Fob-Forwarded-For"] = fake_fwd
            if method == "POST":
                headers["Content-Type"] = "application/json"
                headers["Content-Length"] = str(len(body.encode()))
            req = (
                f"{method} {path} HTTP/1.1\r\n"
                + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
                + f"\r\n{body if method == 'POST' else ''}"
            )
            tls_sock.sendall(req.encode())
            chunks = []
            while True:
                try:
                    chunk = tls_sock.recv(65536)
                except (ssl.SSLError, ConnectionResetError):
                    break
                if not chunk:
                    break
                chunks.append(chunk)
            tls_sock.close()
            text = b"".join(chunks).decode("utf-8", errors="replace")
            head, _, payload = text.partition("\r\n\r\n")
            status = int(head.split(" ")[1])
            headers_out = {}
            for line in head.split("\r\n")[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers_out[k.strip().lower()] = v.strip()
            return status, payload, headers_out

        # 预热：吸收首连接 / 拆装抖动
        for _ in range(3):
            try:
                proxy_request("/healthz")
                break
            except (TimeoutError, ssl.SSLError, ConnectionResetError, OSError):
                continue

        # 无 token → 网关 401
        try:
            status, payload, _ = proxy_request("/api/search", method="POST", body='{"query":"NAS"}')
        except TimeoutError:
            import fcntl
            print("\n[GATEWAY-DEBUG] poll=", gw.poll())
            fl = fcntl.fcntl(gw.stdout, fcntl.F_GETFL)
            fcntl.fcntl(gw.stdout, fcntl.F_SETFL, fl | os.O_NONBLOCK)
            try:
                extra = gw.stdout.read()
            except Exception as e:
                extra = f"<read err {e}>"
            print("[GATEWAY-DEBUG] extra output:", str(extra)[:600])
            gw.kill()
            raise
        assert status == 401
        # 带 token 搜索（真实 IP 203.0.113.5；伪造转发头必须被覆盖）
        status, payload, headers = proxy_request(
            "/api/search", method="POST", use_token=token, body='{"query":"NAS"}',
            fake_fwd="6.6.6.6",
        )
        assert status == 200, payload
        remote_json = json.loads(payload)
        assert remote_json["hits"], "经网关搜索必须命中"

        # ⑤ 与本地模式同构：递归键集合（去 took_ms/open_url/_mode）
        r = run_fob(["search", "NAS"], home=d["home"], vault_path=d["mount"])
        local_json = json.loads(r.stdout)

        def keyshape(obj, exclude=("took_ms", "open_url", "_mode")):
            if isinstance(obj, dict):
                return sorted(f"{k}:{keyshape(v, exclude)}" for k, v in obj.items() if k not in exclude)
            if isinstance(obj, list):
                return sorted(keyshape(v, exclude) for v in obj)
            return type(obj).__name__

        assert keyshape(remote_json) == keyshape(local_json), "经网关与本地 JSON 必须同构"

        # ⑥ 审计含真实 IP（203.0.113.5），且不含 token / 片段
        r = run_fob(["audit", "--tail", "20"], home=d["home"],
                    extra_env={"FENIX_OBSIDIAN_DATA_DIR": str(data_dir)})
        recs = json.loads(r.stdout)["records"]
        search_recs = [x for x in recs if x.get("op") == "search"]
        assert search_recs, "搜索必须留审计"
        assert any(x.get("ip") == "203.0.113.5" for x in search_recs), "审计 ip 必须是 PROXY v2 真实源"
        audit_text = json.dumps(recs, ensure_ascii=False)
        assert token not in audit_text

        # ⑦ 断开盘目录：数据端点 503 disk_offline；鉴权照常
        renamed = d["base"] / "usb-hidden"
        d["mount"].rename(renamed)
        try:
            status, payload, _ = proxy_request("/api/search", method="POST", use_token=token,
                                               body='{"query":"NAS"}')
            assert status == 503
            assert json.loads(payload)["error"]["code"] == "disk_offline"
            # 鉴权仍正常：坏 token 401
            status, payload, _ = proxy_request("/api/search", method="POST", use_token="fob_bad",
                                               body='{"query":"x"}')
            assert status == 401
            # /healthz 照常
            status, payload, _ = proxy_request("/healthz")
            assert status == 200
            # CLI 远端 status 仍可达且报 disk missing（不经网关的 API 侧）
            from fob.serve.remote import RemoteClient

            client = RemoteClient(f"http://127.0.0.1:{api_port}", token)
            st = client.status()
            assert st["disk"] == "missing"
        finally:
            renamed.rename(d["mount"])
    finally:
        gw.terminate()
        try:
            gw.wait(timeout=10)
        except subprocess.TimeoutExpired:
            gw.kill()
        api_server.shutdown()
