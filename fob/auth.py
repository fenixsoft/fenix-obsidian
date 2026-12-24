"""设备 token 与浏览器会话：状态存服务器本地 server.sqlite（MUST NOT 放 USB 盘）。

- token 只存 sha256(token)；32 字节随机数 base64url，fob_ 前缀，只显示一次。
- 会话 sid 只存 sha256(sid)；默认 7 天。
- scope 判权：search / read / write / index。
- 防爆破：按来源 IP 的失败计数 + 指数退避（30s 起、翻倍、上限 1h）；全局限流只兜底。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import data_home, load_server

SCHEMA = """
CREATE TABLE IF NOT EXISTS tokens(
    name         TEXT PRIMARY KEY,
    token_hash   TEXT NOT NULL UNIQUE,
    scopes       TEXT NOT NULL DEFAULT 'search,read',
    created_at   TEXT NOT NULL,
    expires_at   TEXT,
    last_used_at TEXT,
    revoked_at   TEXT
);
CREATE TABLE IF NOT EXISTS sessions(
    sid_hash   TEXT PRIMARY KEY,
    token_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    ip         TEXT NOT NULL DEFAULT '',
    ua         TEXT NOT NULL DEFAULT '',
    revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_name);
"""

# op → 所需 scope（search scope 覆盖只读检索面，read scope 覆盖读取面）
SCOPE_MAP: dict[str, str] = {
    "search": "search",
    "list": "search",
    "tags": "search",
    "links": "search",
    "backlinks": "search",
    "read": "read",
    "render": "read",
    "open": "read",
    "status": "read",
    "add": "write",
    "index": "index",
}


def default_state_db() -> Path:
    # 优先级：显式 env 覆盖（测试 / 多实例隔离）> server.yaml state_db > 默认数据目录
    env = os.environ.get("FENIX_OBSIDIAN_DATA_DIR")
    if env:
        return Path(env) / "server.sqlite"
    scfg = load_server()
    if scfg.get("state_db"):
        return Path(str(scfg["state_db"])).expanduser()
    return data_home() / "server.sqlite"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    p = db_path or default_state_db()
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        p.parent.chmod(0o700)
    except OSError:
        pass
    conn = sqlite3.connect(str(p))
    try:
        p.chmod(0o600)  # 状态库含凭据哈希，收敛权限
    except OSError:
        pass
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    # 迁移：用户名/密码会话不绑定设备 token，principal/scopes 直接记在会话行上
    cols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
    if "principal" not in cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN principal TEXT")
    if "scopes" not in cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN scopes TEXT")
    conn.commit()
    return conn


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def parse_ttl(ttl: str | None) -> str | None:
    """'90d' / 'never' / '30d' → ISO 时间戳；never → None。"""
    if not ttl or ttl.lower() == "never":
        return None
    t = ttl.strip().lower()
    unit = t[-1]
    num = t[:-1]
    if not num.isdigit():
        raise ValueError(f"非法 TTL：{ttl}")
    n = int(num)
    delta = {"d": timedelta(days=n), "h": timedelta(hours=n), "m": timedelta(minutes=n)}.get(unit)
    if delta is None:
        raise ValueError(f"非法 TTL 单位：{ttl}（支持 d/h/m 或 never）")
    return _iso(_utcnow() + delta)


def create_token(conn, name: str, scopes: str, ttl: str | None = "90d") -> str:
    """生成新 token，只在返回值中出现一次。重名即拒绝（撤销后可复用名称）。"""
    if conn.execute("SELECT 1 FROM tokens WHERE name=?", (name,)).fetchone():
        raise ValueError(f"token 名称已存在：{name}")
    raw = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    token = "fob_" + raw
    expires_at = parse_ttl(ttl)
    conn.execute(
        "INSERT INTO tokens(name, token_hash, scopes, created_at, expires_at) VALUES(?,?,?,?,?)",
        (name, hash_token(token), scopes, _iso(_utcnow()), expires_at),
    )
    conn.commit()
    return token


def token_config_line(url: str, token: str, pin: str | None = None) -> str:
    pin_part = f" --pin {pin}" if pin else ""
    return f"fob config set remote --url {url} --token {token}{pin_part}"


def verify_token(conn, token: str) -> dict | None:
    """校验 token；命中则刷新 last_used_at。返回 {'name','scopes'} 或 None。"""
    if not token:
        return None
    h = hash_token(token)
    row = conn.execute("SELECT * FROM tokens WHERE token_hash=?", (h,)).fetchone()
    if row is None or row["revoked_at"]:
        return None
    if row["expires_at"] and row["expires_at"] <= _iso(_utcnow()):
        return None
    conn.execute("UPDATE tokens SET last_used_at=? WHERE name=?", (_iso(_utcnow()), row["name"]))
    conn.commit()
    return {"name": row["name"], "scopes": row["scopes"].split(",")}


def list_tokens(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM tokens ORDER BY created_at").fetchall()
    out = []
    for r in rows:
        out.append({
            "name": r["name"],
            "scopes": r["scopes"],
            "created_at": r["created_at"],
            "expires_at": r["expires_at"],
            "last_used_at": r["last_used_at"],
            "revoked_at": r["revoked_at"],
        })
    return out


def revoke_token(conn, name: str) -> bool:
    cur = conn.execute(
        "UPDATE tokens SET revoked_at=? WHERE name=? AND revoked_at IS NULL",
        (_iso(_utcnow()), name),
    )
    conn.commit()
    return cur.rowcount > 0


def require_scope(scopes: list[str], op: str) -> bool:
    need = SCOPE_MAP.get(op)
    if need is None:
        return False
    return need in scopes or "admin" in scopes


# ── 浏览器会话 ──────────────────────────────────────────────────────
SESSION_TTL_DAYS = 7


def create_session(conn, token_name: str, ip: str = "", ua: str = "", ttl_days: int = SESSION_TTL_DAYS,
                   principal: str | None = None, scopes: str | None = None) -> tuple[str, str]:
    """返回 (sid 明文只此一次, expires_at)。库中只存 sha256(sid)。

    设备 token 会话只传 token_name（scope 从 tokens 表解析）；用户名/密码会话传
    token_name="user:<用户名>" 并把 principal/scopes 记在会话行上（不依赖 tokens 表）。
    """
    sid = secrets.token_urlsafe(32)
    expires = _iso(_utcnow() + timedelta(days=ttl_days))
    conn.execute(
        "INSERT INTO sessions(sid_hash, token_name, created_at, expires_at, ip, ua, principal, scopes) VALUES(?,?,?,?,?,?,?,?)",
        (hash_token(sid), token_name, _iso(_utcnow()), expires, ip, ua[:200], principal, scopes),
    )
    conn.commit()
    return sid, expires


def get_session(conn, sid: str) -> dict | None:
    if not sid:
        return None
    row = conn.execute("SELECT * FROM sessions WHERE sid_hash=?", (hash_token(sid),)).fetchone()
    if row is None or row["revoked_at"]:
        return None
    if row["expires_at"] <= _iso(_utcnow()):
        return None
    if row["token_name"] and row["token_name"].startswith("user:"):
        # 用户名/密码会话：权限记在会话行上，不查 tokens 表
        scopes = [s for s in (row["scopes"] or "").split(",") if s]
        return {
            "principal": row["principal"] or row["token_name"][5:],
            "scopes": scopes,
            "expires_at": row["expires_at"],
        }
    tok = conn.execute("SELECT scopes, revoked_at, expires_at FROM tokens WHERE name=?", (row["token_name"],)).fetchone()
    if tok is None or tok["revoked_at"]:
        return None
    if tok["expires_at"] and tok["expires_at"] <= _iso(_utcnow()):
        return None
    return {
        "principal": row["token_name"],
        "scopes": tok["scopes"].split(","),
        "expires_at": row["expires_at"],
    }


def revoke_session(conn, sid_or_prefix: str) -> int:
    """按完整 sid 或前缀撤销（CLI 只见前缀）；返回撤销数。"""
    if sid_or_prefix.lower() == "all":
        cur = conn.execute(
            "UPDATE sessions SET revoked_at=? WHERE revoked_at IS NULL", (_iso(_utcnow()),)
        )
        conn.commit()
        return cur.rowcount
    # 完整 sid 精确命中
    cur = conn.execute(
        "UPDATE sessions SET revoked_at=? WHERE sid_hash=? AND revoked_at IS NULL",
        (_iso(_utcnow()), hash_token(sid_or_prefix)),
    )
    if cur.rowcount:
        conn.commit()
        return cur.rowcount
    rows = conn.execute("SELECT sid_hash FROM sessions WHERE revoked_at IS NULL").fetchall()
    n = 0
    for r in rows:
        if r["sid_hash"].startswith(sid_or_prefix):
            conn.execute(
                "UPDATE sessions SET revoked_at=? WHERE sid_hash=?", (_iso(_utcnow()), r["sid_hash"])
            )
            n += 1
    conn.commit()
    return n


def list_sessions(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM sessions ORDER BY created_at").fetchall()
    out = []
    for r in rows:
        out.append({
            "sid_prefix": r["sid_hash"][:8],
            "token_name": r["token_name"],
            "principal": r["principal"] if "principal" in r.keys() else None,
            "created_at": r["created_at"],
            "expires_at": r["expires_at"],
            "ip": r["ip"],
            "ua": r["ua"],
            "revoked_at": r["revoked_at"],
        })
    return out


# ── 用户名 / 密码（浏览器登录）────────────────────────────────────────
# 凭据只存加盐 scrypt 哈希（server.yaml: auth.users.<用户名>.password_hash），绝不存明文。
# 浏览器会话时长：勾选「记住我」用 remember_days（缺省 30），否则 session_days（缺省 7）。
ALL_SCOPES = ["search", "read", "write", "index"]
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_hex, hash_hex = stored.split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex),
                            n=int(n), r=int(r), p=int(p), dklen=len(hash_hex) // 2)
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def set_password(username: str, password: str) -> dict:
    """把用户密码的加盐哈希写进 server.yaml（auth.users.<username>）。"""
    from . import config

    if not username or not password:
        raise ValueError("用户名与密码不能为空")
    cfg = config.load_server()
    users = cfg.setdefault("auth", {}).setdefault("users", {})
    entry = dict(users.get(username) or {})
    entry["password_hash"] = hash_password(password)
    entry["created_at"] = _iso(_utcnow())
    users[username] = entry
    config.save_server(cfg)
    return {"ok": True, "username": username}


def verify_user(username: str, password: str) -> dict | None:
    """用户名/密码正确返回 {name, scopes}（缺省全部 scope），否则 None。"""
    from . import config

    if not username or not password:
        return None
    entry = ((config.load_server().get("auth") or {}).get("users") or {}).get(username)
    if not isinstance(entry, dict) or not verify_password(password, str(entry.get("password_hash") or "")):
        return None
    scopes = entry.get("scopes") or ALL_SCOPES
    if isinstance(scopes, str):
        scopes = [s for s in scopes.split(",") if s]
    return {"name": username, "scopes": list(scopes)}


def session_ttl_days(remember: bool) -> int:
    """浏览器会话天数：remember → auth.remember_days（缺省 30），否则 auth.session_days（缺省 7）；夹紧 [1, 365]。"""
    from . import config

    cfg = config.load_server().get("auth") or {}
    default = 30 if remember else SESSION_TTL_DAYS
    raw = cfg.get("remember_days" if remember else "session_days", default)
    try:
        return max(1, min(int(raw), 365))
    except (TypeError, ValueError):
        return default


# ── 防爆破（按真实来源 IP） ─────────────────────────────────────────
FAILURE_WINDOW_S = 60
FAILURE_THRESHOLD = 10
BACKOFF_BASE_S = 30
BACKOFF_MAX_S = 3600


class RateLimiter:
    """进程内按 IP 的鉴权失败退避 + 很高的全局限流兜底。线程安全。

    单个来源的失败绝不影响其他来源（每 IP 独立计数）。
    """

    def __init__(self, threshold: int = FAILURE_THRESHOLD, window_s: float = FAILURE_WINDOW_S,
                 base_s: float = BACKOFF_BASE_S, max_s: float = BACKOFF_MAX_S,
                 global_rps: float = 200.0):
        self.threshold = threshold
        self.window_s = window_s
        self.base_s = base_s
        self.max_s = max_s
        self.global_rps = global_rps
        self._failures: dict[str, list[float]] = {}
        self._penalty_until: dict[str, float] = {}
        self._penalty_count: dict[str, int] = {}
        self._global: list[float] = []
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_s
        for ip in list(self._failures):
            self._failures[ip] = [t for t in self._failures[ip] if t > cutoff]
            if not self._failures[ip]:
                self._failures.pop(ip, None)

    def check(self, ip: str) -> tuple[bool, int]:
        """返回 (allowed, retry_after_s)。退避期内直接拒绝。"""
        now = time.monotonic()
        with self._lock:
            # 全局兜底限流
            self._global = [t for t in self._global if t > now - 1.0]
            if len(self._global) >= int(self.global_rps):
                return False, 1
            self._global.append(now)
            until = self._penalty_until.get(ip, 0)
            if until > now:
                return False, max(1, int(until - now))
            self._prune(now)
            return True, 0

    def record_failure(self, ip: str) -> int:
        """登记一次失败；达到阈值后进入指数退避。返回 retry_after_s（0 = 未触发）。"""
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            self._failures.setdefault(ip, []).append(now)
            if len(self._failures[ip]) >= self.threshold:
                n = self._penalty_count.get(ip, 0) + 1
                self._penalty_count[ip] = n
                delay = min(self.max_s, self.base_s * (2 ** (n - 1)))
                self._penalty_until[ip] = now + delay
                self._failures[ip] = []
                return int(delay)
            return 0

    def record_success(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)
            self._penalty_until.pop(ip, None)
            self._penalty_count.pop(ip, None)
