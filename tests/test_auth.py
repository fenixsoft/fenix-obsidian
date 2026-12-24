"""鉴权与审计：token 生命周期、会话、scope 判权、防爆破、审计不泄密。"""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from fob import audit, auth


@pytest.fixture()
def conn(tmp_path: Path):
    c = auth.connect(tmp_path / "state" / "server.sqlite")
    yield c
    c.close()


# ── token ───────────────────────────────────────────────────────────
def test_token_create_and_verify(conn) -> None:
    token = auth.create_token(conn, "公司电脑", "search,read", "90d")
    assert token.startswith("fob_") and len(token) >= 40
    info = auth.verify_token(conn, token)
    assert info == {"name": "公司电脑", "scopes": ["search", "read"]}
    # 库里只有哈希
    row = conn.execute("SELECT token_hash FROM tokens WHERE name='公司电脑'").fetchone()
    assert token not in row["token_hash"]
    assert auth.hash_token(token) == row["token_hash"]


def test_token_list_never_shows_token(conn) -> None:
    token = auth.create_token(conn, "设备A", "search,read", "90d")
    listing = json.dumps(auth.list_tokens(conn), ensure_ascii=False)
    assert token not in listing
    assert "设备A" in listing


def test_token_revoke_immediate(conn) -> None:
    token = auth.create_token(conn, "待撤销", "search", "90d")
    assert auth.verify_token(conn, token) is not None
    assert auth.revoke_token(conn, "待撤销") is True
    assert auth.verify_token(conn, token) is None


def test_token_ttl_expiry(conn) -> None:
    token = auth.create_token(conn, "短命", "search", "0d")
    # 0d → 已过期
    assert auth.verify_token(conn, token) is None


def test_token_never_ttl(conn) -> None:
    token = auth.create_token(conn, "永久", "search", "never")
    assert auth.verify_token(conn, token) is not None
    row = conn.execute("SELECT expires_at FROM tokens WHERE name='永久'").fetchone()
    assert row["expires_at"] is None


def test_duplicate_name_rejected(conn) -> None:
    auth.create_token(conn, "设备A", "search", "90d")
    with pytest.raises(ValueError):
        auth.create_token(conn, "设备A", "search", "90d")


def test_scope_map(conn) -> None:
    assert auth.require_scope(["search"], "search")
    assert auth.require_scope(["search"], "list")
    assert auth.require_scope(["search"], "tags")
    assert auth.require_scope(["read"], "read")
    assert auth.require_scope(["read"], "render")
    assert auth.require_scope(["write"], "add")
    assert auth.require_scope(["index"], "index")
    assert not auth.require_scope(["search"], "read")
    assert not auth.require_scope(["search"], "add")
    assert not auth.require_scope(["read"], "index")


# ── 会话 ────────────────────────────────────────────────────────────
def test_session_lifecycle(conn) -> None:
    auth.create_token(conn, "浏览器", "search,read", "90d")
    sid, expires = auth.create_session(conn, "浏览器", ip="203.0.113.5", ua="UA/1")
    assert len(sid) >= 40
    info = auth.get_session(conn, sid)
    assert info["principal"] == "浏览器"
    assert "search" in info["scopes"]
    assert expires.endswith("+00:00") or "T" in expires
    # 库中只有哈希
    rows = conn.execute("SELECT sid_hash FROM sessions").fetchall()
    assert all(sid not in r["sid_hash"] for r in rows)
    # 前缀撤销（CLI 只见前缀）
    n = auth.revoke_session(conn, auth.list_sessions(conn)[0]["sid_prefix"])
    assert n == 1
    assert auth.get_session(conn, sid) is None


def test_session_revoked_when_token_revoked(conn) -> None:
    auth.create_token(conn, "联动", "search", "90d")
    sid, _ = auth.create_session(conn, "联动")
    assert auth.get_session(conn, sid) is not None
    auth.revoke_token(conn, "联动")
    assert auth.get_session(conn, sid) is None, "token 撤销后会话必须失效"


# ── 防爆破 ──────────────────────────────────────────────────────────
def test_rate_limiter_backoff_per_ip() -> None:
    rl = auth.RateLimiter(threshold=10, window_s=60, base_s=30, max_s=3600, global_rps=10_000)
    for _ in range(9):
        assert rl.check("1.2.3.4")[0] is True
        assert rl.record_failure("1.2.3.4") == 0
    allowed, retry = rl.check("1.2.3.4")
    assert allowed is True
    assert rl.record_failure("1.2.3.4") >= 30, "第 10 次失败触发 30s 退避"
    allowed, retry = rl.check("1.2.3.4")
    assert allowed is False and retry >= 25, "退避期内拒绝并给出重试秒数"
    # 另一 IP 不受影响
    allowed, _ = rl.check("5.6.7.8")
    assert allowed is True


def test_rate_limiter_exponential_and_cap() -> None:
    rl = auth.RateLimiter(threshold=2, window_s=3600, base_s=30, max_s=3600, global_rps=10_000)
    rl.record_failure("9.9.9.9")
    d1 = rl.record_failure("9.9.9.9")
    allowed, _ = rl.check("9.9.9.9")
    assert allowed is False
    rl.record_failure("9.9.9.9")
    d2 = rl.record_failure("9.9.9.9")
    assert d2 == d1 * 2, "指数翻倍"
    for _ in range(20):
        d = rl.record_failure("9.9.9.9")
    assert d <= 3600, "退避上限 1 小时"


# ── 审计 ────────────────────────────────────────────────────────────
def test_audit_jsonl_fields_and_no_secrets(tmp_path: Path) -> None:
    state_db = tmp_path / "state" / "server.sqlite"
    token = "fob_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
    audit.append(state_db, op="search", principal="公司电脑", ip="203.0.113.5",
                 arg=f"NAS {token}", status=200, ms=12, request_id="req-1")
    audit.append(state_db, op="viewer:POST /api/fs/write", principal="session:abc", ip="203.0.113.5",
                 arg="/api/fs/write", status=204, ms=5, request_id="req-2")
    recs = audit.read(state_db, tail=10)
    assert recs[0]["op"] == "search"
    for key in ("ts", "principal", "ip", "op", "arg", "status", "ms", "request_id"):
        assert key in recs[0]
    assert recs[0]["arg"].startswith("NAS fob_…"), "审计中的 token 必须掩码"
    full = (audit.audit_dir(state_db)).glob("audit-*.jsonl")
    text = "".join(p.read_text(encoding="utf-8") for p in full)
    assert token not in text, "审计全文不得含完整 token"


def test_audit_arg_truncated(tmp_path: Path) -> None:
    state_db = tmp_path / "s.db"
    audit.append(state_db, op="search", arg="x" * 500)
    recs = audit.read(state_db)
    assert len(recs[0]["arg"]) <= 200


def test_state_db_permissions(tmp_path: Path) -> None:
    p = tmp_path / "state" / "server.sqlite"
    conn = auth.connect(p)
    auth.create_token(conn, "x", "search", "90d")
    conn.close()
    mode = stat.S_IMODE(p.stat().st_mode)
    assert mode == 0o600, f"server.sqlite 权限应为 0600，实际 {oct(mode)}"


# ── 用户名/密码登录（浏览器会话）────────────────────────────────────
@pytest.fixture()
def iso_cfg(tmp_path: Path, monkeypatch):
    d = tmp_path / "cfg"
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(d))
    return d


def test_password_hash_roundtrip_and_reject(iso_cfg) -> None:
    from fob import config

    auth.set_password("icyfenix", "efflying")
    stored = config.load_server()["auth"]["users"]["icyfenix"]["password_hash"]
    assert stored.startswith("scrypt$") and "efflying" not in stored, "只存加盐哈希"
    assert auth.verify_user("icyfenix", "efflying") == {"name": "icyfenix", "scopes": ["search", "read", "write", "index"]}
    assert auth.verify_user("icyfenix", "wrong") is None
    assert auth.verify_user("nobody", "efflying") is None


def test_user_session_not_bound_to_token(conn) -> None:
    sid, _ = auth.create_session(conn, "user:icyfenix", principal="icyfenix", scopes="search,read,write", ttl_days=30)
    info = auth.get_session(conn, sid)
    assert info["principal"] == "icyfenix" and info["scopes"] == ["search", "read", "write"]
    # CLI 只见 sid 哈希前缀；list_sessions 对密码会话也给出 principal
    listed = auth.list_sessions(conn)[0]
    assert listed["principal"] == "icyfenix"
    assert auth.revoke_session(conn, listed["sid_prefix"]) == 1
    assert auth.get_session(conn, sid) is None


def test_session_ttl_from_config(iso_cfg) -> None:
    from fob import config

    assert auth.session_ttl_days(remember=False) == 7 and auth.session_ttl_days(remember=True) == 30
    config.save_server({"auth": {"session_days": 3, "remember_days": 45}})
    assert auth.session_ttl_days(remember=False) == 3
    assert auth.session_ttl_days(remember=True) == 45
