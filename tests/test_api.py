"""查询 API：Bearer/scope/穿越/离线/限额/内部端点/审计/限流/multipart。"""

from __future__ import annotations

import http.client
import json
import os
import shutil
from pathlib import Path
from urllib.parse import quote

import pytest

from fob import audit, auth
from fob.init import init_disk
from fob.serve.api import FobAPI, start_server
from tests.fixtures.make_fixtures import generate_all


@pytest.fixture()
def api_setup(tmp_path: Path, monkeypatch):
    # 隔离配置与状态库
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(home / ".config" / "fenix-obsidian"))
    monkeypatch.setenv("FENIX_OBSIDIAN_DATA_DIR", str(home / ".local" / "share" / "fenix-obsidian"))
    monkeypatch.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "none")

    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    generate_all(root / "vaults" / "fenix")
    from fob.index import store, sync

    conn = store.create_db(root / "index" / "fob.sqlite")
    sync.sync_disk(root, conn)
    conn.close()

    secret = "unit-test-secret"
    api = FobAPI(root, internal_secret=secret, watch_interval_s=3600)
    server, _thread = start_server(api, "127.0.0.1", 0)
    port = server.server_address[1]

    auth_conn = auth.connect()
    full_token = auth.create_token(auth_conn, "测试设备", "search,read,write,index", "90d")
    ro_token = auth.create_token(auth_conn, "只读检索", "search", "90d")
    auth_conn.close()

    yield {
        "base": f"127.0.0.1:{port}",
        "secret": secret,
        "root": root,
        "token": full_token,
        "ro_token": ro_token,
        "home": home,
    }
    server.shutdown()


def _req(base: str, method: str, path: str, token: str | None = None,
         body: bytes | dict | None = None, headers: dict | None = None):
    hdrs = dict(headers or {})
    data = b""
    if isinstance(body, dict):
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    elif isinstance(body, bytes):
        data = body
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    # http.client 请求行仅允许 ASCII：非 ASCII 字符按 URL 规则百分号编码
    path = quote(path, safe="/?&=%[]:@!$'()*+,;~-._")
    conn = http.client.HTTPConnection(base, timeout=30)
    conn.request(method, path, body=data, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read()
    rid = resp.getheader("X-Fob-Request-Id")
    conn.close()
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        parsed = raw
    return resp.status, parsed, resp.getheaders(), rid


# ── 基础与鉴权 ──────────────────────────────────────────────────────
def test_health_no_auth(api_setup) -> None:
    s = api_setup
    status, payload, headers, rid = _req(s["base"], "GET", "/health")
    assert status == 200
    assert payload["ok"] is True
    assert payload["version"]
    assert rid, "每个响应必须带 X-Fob-Request-Id"


def test_no_token_unauthorized(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", body={"query": "NAS"})
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


def test_bad_token_unauthorized(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", token="fob_wrong", body={"query": "NAS"})
    assert status == 401
    assert payload["error"]["code"] == "unauthorized"


def test_scope_insufficient_forbidden(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "GET", "/api/read?relpath=10-Notes/家庭网络.md", token=s["ro_token"])
    assert status == 403
    assert payload["error"]["code"] == "forbidden"
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", token=s["ro_token"], body={"query": "NAS"})
    assert status == 200, "search scope 可用 search"


def test_search_matches_local_shape(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", token=s["token"], body={"query": "NAS"})
    assert status == 200
    for key in ("query", "mode_used", "took_ms", "hits"):
        assert key in payload
    assert payload["hits"], "fixture vault 应命中 NAS"
    h = payload["hits"][0]
    for key in ("rank", "relpath", "title", "ext", "locator", "snippet", "score", "sources", "open_url"):
        assert key in h
    assert "_mode" not in payload, "服务端不输出 _mode（客户端补）"


def test_open_url_uses_public_url_when_configured(api_setup) -> None:
    """API 的客户端都是经网关而来的远程方：配置了 public_url 时，search 命中与
    /api/open 的深链必须以公网基址开头，而不是服务本机的 127.0.0.1:27125。"""
    s = api_setup
    cfg_dir = Path(os.environ["FENIX_OBSIDIAN_CONFIG_DIR"])
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "server.yaml").write_text('public_url: "https://home.example:27123"\n', encoding="utf-8")
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", token=s["token"], body={"query": "NAS"})
    assert status == 200 and payload["hits"]
    for h in payload["hits"]:
        assert h["open_url"].startswith("https://home.example:27123/vault/"), h["open_url"]
    rel = payload["hits"][0]["relpath"]
    status, payload, _, _ = _req(s["base"], "GET", f"/api/open?relpath={quote(rel)}", token=s["token"])
    assert status == 200
    assert payload["url"].startswith("https://home.example:27123/vault/"), payload["url"]


# ── 路径穿越 ────────────────────────────────────────────────────────
def test_traversal_blocked(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "GET", "/api/read?relpath=../../etc/passwd", token=s["token"])
    assert status == 400
    assert payload["error"]["code"] == "invalid_path"


# ── 盘离线 ──────────────────────────────────────────────────────────
def test_disk_offline_semantics(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(home / ".config" / "fenix-obsidian"))
    monkeypatch.setenv("FENIX_OBSIDIAN_DATA_DIR", str(home / ".local" / "share" / "fenix-obsidian"))
    monkeypatch.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "none")
    secret = "offline-secret"
    api = FobAPI(tmp_path / "missing-disk", internal_secret=secret)
    server, _ = start_server(api, "127.0.0.1", 0)
    base = f"127.0.0.1:{server.server_address[1]}"
    auth_conn = auth.connect()
    token = auth.create_token(auth_conn, "t", "search,read", "90d")
    auth_conn.close()
    try:
        # /health 照常
        status, payload, _, _ = _req(base, "GET", "/health")
        assert status == 200 and payload["ok"] is True
        # 数据端点 503 disk_offline
        status, payload, _, _ = _req(base, "POST", "/api/search", token=token, body={"query": "x"})
        assert status == 503
        assert payload["error"]["code"] == "disk_offline"
        assert "USB 资料盘未插在服务器上" in payload["error"]["hint"]
        # /api/status 照常（Bearer）
        status, payload, _, _ = _req(base, "GET", "/api/status", token=token)
        assert status == 200
        assert payload["disk"] == "missing"
        # 鉴权仍工作：坏 token 401
        status, payload, _, _ = _req(base, "GET", "/api/status", token="fob_bad")
        assert status == 401
        # 内部轮询免 Bearer
        status, payload, _, _ = _req(base, "GET", "/api/status", headers={"X-Fob-Internal": secret})
        assert status == 200 and payload["disk"] == "missing"
    finally:
        server.shutdown()


# ── 请求限额 ────────────────────────────────────────────────────────
def test_body_too_large_413(api_setup) -> None:
    s = api_setup
    big = {"query": "x", "pad": "y" * (2 << 20)}
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", token=s["token"], body=big)
    assert status == 413


# ── 内部会话端点 ────────────────────────────────────────────────────
def test_internal_session_endpoints(api_setup) -> None:
    s = api_setup
    hdr = {"X-Fob-Internal": s["secret"]}
    # 无内部头 → 拒绝
    status, _, _, _ = _req(s["base"], "POST", "/api/auth/session", body={"token": s["token"]})
    assert status == 403
    # 创建
    status, payload, _, _ = _req(s["base"], "POST", "/api/auth/session", body={"token": s["token"]}, headers=hdr)
    assert status == 200
    sid = payload["sid"]
    assert payload["expires_at"]
    # 校验
    status, payload, _, _ = _req(s["base"], "GET", f"/api/auth/session/{sid}", headers=hdr)
    assert status == 200
    assert payload["principal"] == "测试设备"
    assert "search" in payload["scopes"]
    # 撤销
    status, _, _, _ = _req(s["base"], "DELETE", f"/api/auth/session/{sid}", headers=hdr)
    assert status == 204
    # 再校验 404
    status, payload, _, _ = _req(s["base"], "GET", f"/api/auth/session/{sid}", headers=hdr)
    assert status == 404


def test_internal_endpoints_require_loopback_header_only(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "GET", "/api/auth/session/whatever", headers={"X-Fob-Internal": "wrong"})
    assert status == 403


# ── 审计 ────────────────────────────────────────────────────────────
def test_audit_written_with_ip_and_no_snippet(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(
        s["base"], "POST", "/api/search", token=s["token"], body={"query": "NAS"},
        headers={"X-Fob-Forwarded-For": "203.0.113.5"},
    )
    assert status == 200
    snippet_text = payload["hits"][0]["snippet"]
    state_db = s["home"] / ".local" / "share" / "fenix-obsidian" / "server.sqlite"
    recs = audit.read(state_db, tail=10)
    assert recs, "必须写审计"
    search_recs = [r for r in recs if r["op"] == "search"]
    assert search_recs
    rec = search_recs[-1]
    assert rec["ip"] == "203.0.113.5", "审计 ip 必须取 X-Fob-Forwarded-For"
    assert rec["principal"] == "测试设备"
    assert rec["status"] == 200
    audit_text = json.dumps(recs, ensure_ascii=False)
    assert s["token"] not in audit_text
    clean_snippet = snippet_text.replace("«", "").replace("»", "")
    assert clean_snippet not in audit_text, "审计不得包含返回片段文本"


def test_unauthorized_also_audited(api_setup) -> None:
    s = api_setup
    _req(s["base"], "POST", "/api/search", token="fob_bad", body={"query": "x"})
    state_db = s["home"] / ".local" / "share" / "fenix-obsidian" / "server.sqlite"
    recs = audit.read(state_db, tail=5)
    assert any(r["status"] == 401 for r in recs)


# ── 限流 ────────────────────────────────────────────────────────────
def test_rate_limit_per_ip(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(home / ".config" / "fenix-obsidian"))
    monkeypatch.setenv("FENIX_OBSIDIAN_DATA_DIR", str(home / ".local" / "share" / "fenix-obsidian"))
    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    secret = "rl-secret"
    api = FobAPI(root, internal_secret=secret)
    server, _ = start_server(api, "127.0.0.1", 0)
    base = f"127.0.0.1:{server.server_address[1]}"
    auth_conn = auth.connect()
    token = auth.create_token(auth_conn, "t", "search", "90d")
    auth_conn.close()
    try:
        # 同一 IP 11 次错误 token
        codes = []
        for i in range(11):
            status, payload, _, _ = _req(base, "POST", "/api/search", token=f"fob_bad_{i}",
                                          body={"query": "x"}, headers={"X-Fob-Forwarded-For": "10.1.1.1"})
            codes.append(status)
        assert codes[:10] == [401] * 10
        assert codes[10] == 429, "第 11 次起 429"
        # 429 带 retry_after_s
        status, payload, _, _ = _req(base, "POST", "/api/search", token="fob_bad",
                                      body={"query": "x"}, headers={"X-Fob-Forwarded-For": "10.1.1.1"})
        assert status == 429
        assert payload["error"]["code"] == "rate_limited"
        # 另一 IP 正常
        status, payload, _, _ = _req(base, "POST", "/api/search", token=token,
                                      body={"query": "NAS"}, headers={"X-Fob-Forwarded-For": "10.1.1.2"})
        assert status == 200, "单个来源的失败不得影响其他来源"
    finally:
        server.shutdown()


# ── 其他端点 ────────────────────────────────────────────────────────
def test_list_tags_links_open(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "GET", "/api/list", token=s["token"])
    assert status == 200 and "files" in payload
    status, payload, _, _ = _req(s["base"], "GET", "/api/tags", token=s["token"])
    assert status == 200 and "tags" in payload
    status, payload, _, _ = _req(s["base"], "GET", "/api/links?relpath=10-Notes/家庭网络.md", token=s["token"])
    assert status == 200 and "links" in payload
    status, payload, _, _ = _req(s["base"], "GET", "/api/backlinks?relpath=NAS.md", token=s["token"])
    assert status == 200 and "backlinks" in payload
    status, payload, _, _ = _req(s["base"], "GET", "/api/open?relpath=Home.md", token=s["token"])
    assert status == 200
    assert payload["url"].startswith("http://127.0.0.1:27125/vault/")


def test_render_png(api_setup) -> None:
    s = api_setup
    status, payload, headers, _ = _req(s["base"], "GET", "/api/render?relpath=40-References/架构文档.pdf&page=1", token=s["token"])
    assert status == 200
    raw = payload if isinstance(payload, bytes) else b""
    assert raw[:4] == b"\x89PNG"


def test_add_multipart_and_searchable(api_setup) -> None:
    s = api_setup
    boundary = "fobtestboundary"
    content = "# 上传笔记\n\n独特的上传考拉文本。\n"
    body = (
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"file\"; filename=\"uploaded.md\"\r\n"
        f"Content-Type: text/markdown\r\n\r\n"
        f"{content}\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    status, payload, _, _ = _req(
        s["base"], "POST", "/api/add", token=s["token"], body=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert status == 200, str(payload)
    assert payload["added"] == ["00-Inbox/uploaded.md"]
    status, payload, _, _ = _req(s["base"], "POST", "/api/search", token=s["token"],
                                  body={"query": "上传考拉"})
    assert status == 200
    assert payload["hits"], "API add 后必须可检索"


def test_index_endpoint(api_setup) -> None:
    s = api_setup
    status, payload, _, _ = _req(s["base"], "POST", "/api/index", token=s["token"], body={})
    assert status == 200
    assert payload["ok"] is True
    assert payload["stats"]["docs"] > 0


def test_session_create_with_username_password(api_setup) -> None:
    """浏览器登录：用户名/密码换会话；remember 决定会话时长；会话解析出用户与全部 scope。"""
    from fob import config
    s = api_setup
    hdr = {"X-Fob-Internal": s["secret"]}
    cfg_dir = Path(os.environ["FENIX_OBSIDIAN_CONFIG_DIR"])
    cfg_dir.mkdir(parents=True, exist_ok=True)
    config.save_server({"auth": {"users": {"icyfenix": {"password_hash": auth.hash_password("efflying")}}}})

    status, payload, _, _ = _req(s["base"], "POST", "/api/auth/session", body={"username": "icyfenix", "password": "efflying"}, headers=hdr)
    assert status == 200 and payload["sid"]
    assert payload["max_age_s"] == 7 * 86400
    assert payload["principal"] == "icyfenix", "审计用 principal 必须是用户名而非 sid 前缀"

    status, payload, _, _ = _req(s["base"], "POST", "/api/auth/session", body={"username": "icyfenix", "password": "nope"}, headers=hdr)
    assert status == 401

    status, payload, _, _ = _req(s["base"], "POST", "/api/auth/session", body={"username": "icyfenix", "password": "efflying", "remember": True}, headers=hdr)
    assert status == 200 and payload["max_age_s"] == 30 * 86400

    status, payload, _, _ = _req(s["base"], "GET", f"/api/auth/session/{payload['sid']}", headers=hdr)
    assert payload == {"principal": "icyfenix", "scopes": ["search", "read", "write", "index"]}
