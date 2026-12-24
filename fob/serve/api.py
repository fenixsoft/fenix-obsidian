"""fob serve：查询 API（默认 127.0.0.1:27124）。

- Bearer 自校验 + scope 判权（不依赖网关）
- 路径穿越防护（resolve 后必须在 vault 根内）
- 请求体上限：JSON 1 MB、/api/add multipart 100 MB → 413
- 盘离线语义：/health、/api/status、鉴权照常；数据类端点一律 503 disk_offline
- 内部端点（/api/auth/session*、/api/status 轮询）仅 loopback + X-Fob-Internal
- 每个 /api/* 请求写审计（含鉴权失败）；ip 取 X-Fob-Forwarded-For 否则 socket 对端
"""

from __future__ import annotations

import json
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import __version__, auth, audit, config
from ..errors import FobError
from ..index import store, sync
from ..index.watcher import DiskWatcher
from ..read import read_content, render_page
from ..search import pipeline

JSON_LIMIT = 1 << 20          # 1 MB
ADD_LIMIT = 100 << 20         # 100 MB

# op 名（scope 判权与审计用）
ROUTE_OP = {
    "/api/search": "search",
    "/api/read": "read",
    "/api/render": "render",
    "/api/list": "list",
    "/api/tags": "tags",
    "/api/links": "links",
    "/api/backlinks": "backlinks",
    "/api/open": "open",
    "/api/add": "add",
    "/api/index": "index",
    "/api/status": "status",
}

# 错误 code → HTTP 状态
STATUS_MAP = {
    "unauthorized": 401,
    "forbidden": 403,
    "invalid_path": 400,
    "bad_request": 400,
    "not_found": 404,
    "disk_offline": 503,
    "needs_index": 409,
    "needs_ocr": 422,
    "needs_libreoffice": 422,
    "rate_limited": 429,
    "payload_too_large": 413,
    "conflict": 409,
    "pin_mismatch": 502,
    "remote_unavailable": 501,
    "render_failed": 500,
    "not_implemented": 501,
}


def http_status_for(err: FobError) -> int:
    return STATUS_MAP.get(err.code, 500)


def error_payload(err: FobError) -> dict:
    return err.payload()


class FobAPI:
    """API 服务实例：root 可为 None（盘未配置 → 全部数据端点离线）。"""

    def __init__(self, root: Path | None, internal_secret: str | None = None,
                 watch_interval_s: float | None = None):
        self.root = Path(root).expanduser() if root else None
        self.server_cfg = config.load_server()
        self.internal_secret = internal_secret
        if self.internal_secret is None:
            self.internal_secret = self.server_cfg.get("internal_secret", "")
        self.rate_limiter = auth.RateLimiter()
        self.vault_dir: Path | None = None
        if self.root is not None:
            from .. import paths as _paths

            vault_name = _paths.read_marker(self.root).get("vault") or config.load_disk(self.root).get("vault") or ""
            self.vault_dir = self.root / "vaults" / vault_name
        self.watcher: DiskWatcher | None = None
        if watch_interval_s is None:
            watch_interval_s = float((self.server_cfg.get("index") or {}).get("watch_interval_s", 10))
        self.watch_interval_s = watch_interval_s
        self._conn_cache: dict = {}

    # ── 索引连接（带盘在线检查） ─────────────────────────────────
    def disk_online(self) -> bool:
        return bool(self.root) and (self.root / ".fob-disk").is_file()

    def conn(self):
        if not self.disk_online():
            raise FobError("disk_offline", "资料盘离线", "USB 资料盘未插在服务器上")
        db = self.root / "index" / "fob.sqlite"
        conn = store.connect(db)
        # 服务端索引由 watcher 维护；查询前不做有界同步
        return conn

    def embedder(self):
        if not self.disk_online():
            return None
        from ..index.embeddings import cached_probe

        emb, _ = cached_probe(self.root, config.load_disk(self.root))
        return emb

    def start_watcher(self) -> None:
        if self.watcher is not None:
            return
        if self.root is None:
            return
        self.watcher = DiskWatcher(self.root, interval=self.watch_interval_s)
        self.watcher.start()

    def stop_watcher(self) -> None:
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher = None

    # ── 端点实现（返回 payload dict 或 (bytes, content_type)） ──
    def h_health(self, ctx) -> dict:
        return {"ok": True, "version": __version__}

    def h_status(self, ctx) -> dict:
        st: dict = {
            "ok": False,
            "disk": "missing",
            "root": str(self.root) if self.root else None,
            "vault": None,
            "pending_changes": None,
            "embeddings": None,
            "hint": None,
        }
        if self.root is None:
            st["hint"] = "服务器尚未配置资料盘路径"
            return st
        if not self.disk_online():
            st["hint"] = f"资料盘不在预期位置：{self.root}"
            return st
        from .. import paths as _paths

        marker = _paths.read_marker(self.root)
        st["ok"] = True
        st["disk"] = "ok"
        st["vault"] = marker.get("vault")
        db = self.root / "index" / "fob.sqlite"
        if db.is_file() and self.vault_dir is not None:
            conn = store.connect(db)
            try:
                st["pending_changes"] = sync.count_pending(self.vault_dir, conn)
                emb_meta = store.get_meta(conn, "embeddings")
                st["embeddings"] = "disabled" if emb_meta == "disabled" else (emb_meta or None)
            finally:
                conn.close()
        return st

    def h_search(self, ctx) -> dict:
        body = ctx["json"]
        query = str(body.get("query", "")).strip()
        if not query:
            raise FobError("bad_request", "缺少 query")
        conn = self.conn()
        try:
            return pipeline.search(
                conn,
                query,
                limit=int(body.get("limit", 10)),
                ext=body.get("ext"),
                path=body.get("path"),
                tag=body.get("tag"),
                mode=body.get("mode", "auto"),
                group_by_doc=bool(body.get("group_by_doc")),
                full=bool(body.get("full")),
                embedder=self.embedder(),
                open_url_fn=self._open_url_fn(),
            )
        finally:
            conn.close()

    def _open_url_fn(self):
        from ..read import make_open_url_fn

        if self.root is None:
            return None
        return make_open_url_fn(self.root, self._open_url_mode())

    def _open_url_mode(self) -> str:
        # API 的客户端都是经网关而来的远程方（笔记本上的 fob 远程模式、浏览器）：
        # 配置了 public_url 时深链必须用公网基址，否则远程客户端拿到的是它自己机器的
        # 127.0.0.1:27125；未配置 public_url 时退回本地基址（本机调试）。
        return "remote" if str(config.load_server().get("public_url") or "").strip() else "local"

    def h_read(self, ctx) -> dict:
        q = ctx["query"]
        conn = self.conn()
        try:
            lines = None
            if q.get("lines"):
                try:
                    a, b = str(q["lines"]).split("-", 1)
                    lines = (int(a), int(b))
                except ValueError:
                    raise FobError("bad_request", "lines 形如 10-20")
            return read_content(
                self.vault_dir,
                q.get("relpath", ""),
                page=int(q["page"]) if q.get("page") else None,
                slide=int(q["slide"]) if q.get("slide") else None,
                section=q.get("section"),
                passage_no=int(q["passage"]) if q.get("passage") else None,
                lines=lines,
                max_chars=int(q["max_chars"]) if q.get("max_chars") else None,
                conn=conn,
            )
        finally:
            conn.close()

    def h_render(self, ctx):
        q = ctx["query"]
        out = ctx["tmp_dir"] / f"render-{uuid.uuid4().hex}.png"
        res = render_page(
            self.vault_dir,
            q.get("relpath", ""),
            int(q["page"]) if q.get("page") else None,
            out,
            slide=int(q["slide"]) if q.get("slide") else None,
            dpi=int(q.get("dpi", 150)),
        )
        data = out.read_bytes()
        try:
            out.unlink()
        except OSError:
            pass
        return data, "image/png"

    def h_list(self, ctx) -> dict:
        q = ctx["query"]
        conn = self.conn()
        try:
            return {
                **(read_list(conn, ext=q.get("ext"), path=q.get("path"), tag=q.get("tag"),
                             limit=int(q.get("limit", 100)), sort=q.get("sort", "mtime"))),
            }
        finally:
            conn.close()

    def h_tags(self, ctx) -> dict:
        conn = self.conn()
        try:
            return read_tags(conn)
        finally:
            conn.close()

    def h_links(self, ctx) -> dict:
        conn = self.conn()
        try:
            return read_links(conn, ctx["query"].get("relpath", ""))
        finally:
            conn.close()

    def h_backlinks(self, ctx) -> dict:
        conn = self.conn()
        try:
            return read_backlinks(conn, ctx["query"].get("relpath", ""))
        finally:
            conn.close()

    def h_open(self, ctx) -> dict:
        from ..read import open_url

        if self.root is None:
            raise FobError("disk_offline", "资料盘离线", "USB 资料盘未插在服务器上")
        relpath = ctx["query"].get("relpath", "")
        return {
            "url": open_url(self.root, relpath, self._open_url_mode()),
            "vault_id": self._vault_id(),
        }

    def _vault_id(self) -> str | None:
        from ..read import find_vault_id
        from .. import paths as _paths

        if self.root is None:
            return None
        vault_name = _paths.read_marker(self.root).get("vault") or ""
        return find_vault_id(self.root, vault_name) or vault_name

    def h_add(self, ctx) -> dict:
        from ..read import add_to_vault

        conn = self.conn()
        try:
            def sync_fn():
                return sync.sync_disk(self.root, conn, embedder=self.embedder())

            files = ctx.get("files") or []
            if files:
                # multipart：把上传文件落到临时目录后走 add_to_vault
                import tempfile

                added: list[str] = []
                duplicates: list[str] = []
                with tempfile.TemporaryDirectory(prefix="fob-upload-") as td:
                    for f in files:
                        p = Path(td) / Path(f["filename"]).name
                        p.write_bytes(f["content"])
                        res = add_to_vault(self.root, conn, source=p, to=ctx.get("to") or "00-Inbox", sync_fn=None)
                        added.extend(res["added"])
                        duplicates.extend(res["duplicates"])
                stats = sync_fn() if added else None
                return {"ok": True, "added": added, "duplicates": duplicates, "stats": stats}
            body = ctx["json"]
            text = body.get("text")
            if text:
                res = add_to_vault(self.root, conn, source=None, title=body.get("title"),
                                   text=text, sync_fn=sync_fn)
                return res
            raise FobError("bad_request", "/api/add 需要 multipart 文件或 JSON {text,title}")
        finally:
            conn.close()

    def h_index(self, ctx) -> dict:
        conn = self.conn()
        try:
            body = ctx["json"] or {}
            embedder = self.embedder()
            stats = sync.sync_disk(self.root, conn, embedder=embedder, rebuild=bool(body.get("rebuild")))
            return {"ok": True, "stats": stats}
        finally:
            conn.close()

    # ── 内部会话端点（网关专用） ─────────────────────────────────
    def _internal_ok(self, handler) -> bool:
        ip = handler.client_address[0]
        if ip not in ("127.0.0.1", "::1"):
            return False
        secret = self.internal_secret or ""
        if not secret:
            # 未配置 internal_secret（未 init --server）：内部通道一律关闭，
            # 绝不允许空头 == 空密钥的恒真旁路（否则 loopback 免 Bearer 判权）
            return False
        return handler.headers.get("X-Fob-Internal", "") == secret

    def h_session_create(self, ctx) -> dict:
        body = ctx["json"] or {}
        if body.get("username") is not None:
            # 浏览器用户名/密码登录：会话不绑定设备 token，权限记在会话行上
            user = auth.verify_user(str(body.get("username") or ""), str(body.get("password") or ""))
            if user is None:
                raise FobError("unauthorized", "用户名或密码错误")
            ttl = auth.session_ttl_days(remember=bool(body.get("remember")))
            sid, expires = auth.create_session(
                ctx["auth_conn"], f"user:{user['name']}", ip=ctx["ip"],
                ua=ctx["headers"].get("User-Agent", ""), ttl_days=ttl,
                principal=user["name"], scopes=",".join(user["scopes"]),
            )
            return {"sid": sid, "expires_at": expires, "max_age_s": ttl * 86400, "principal": user["name"]}
        token = str(body.get("token") or "")
        info = auth.verify_token(ctx["auth_conn"], token)
        if info is None:
            raise FobError("unauthorized", "token 无效或已撤销")
        sid, expires = auth.create_session(ctx["auth_conn"], info["name"],
                                           ip=ctx["ip"], ua=ctx["headers"].get("User-Agent", ""))
        return {"sid": sid, "expires_at": expires, "max_age_s": auth.SESSION_TTL_DAYS * 86400, "principal": info["name"]}

    def h_session_get(self, ctx, sid: str) -> dict | None:
        info = auth.get_session(ctx["auth_conn"], sid)
        if info is None:
            return None
        return {"principal": info["principal"], "scopes": info["scopes"]}

    def h_session_delete(self, ctx, sid: str) -> bool:
        return auth.revoke_session(ctx["auth_conn"], sid) > 0


# read.py 函数的本地别名（避免循环导入）
def read_list(conn, **kw):
    from ..read import list_docs

    return list_docs(conn, **kw)


def read_tags(conn):
    from ..read import collect_tags

    return collect_tags(conn)


def read_links(conn, relpath):
    from ..read import links_of

    return links_of(conn, relpath)


def read_backlinks(conn, relpath):
    from ..read import backlinks_of

    return backlinks_of(conn, relpath)


def make_handler(api: FobAPI):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "fob/" + __version__

        def log_message(self, fmt, *args):  # 安静：审计已是唯一日志
            pass

        # ── 响应工具 ────────────────────────────────────────
        def _send(self, status: int, body: bytes, content_type: str = "application/json",
                  request_id: str = "", extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if request_id:
                self.send_header("X-Fob-Request-Id", request_id)
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_json(self, status: int, payload: dict, request_id: str = "") -> None:
            self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                       request_id=request_id)

        def _send_error_obj(self, err: FobError, request_id: str, retry_after: int | None = None) -> None:
            status = http_status_for(err)
            extra = {"Retry-After": str(retry_after)} if retry_after else None
            self._send_json(status, err.payload(), request_id=request_id)

        # ── 请求解析 ────────────────────────────────────────
        def _client_ip(self) -> str:
            fwd = self.headers.get("X-Fob-Forwarded-For", "")
            return fwd.strip() or (self.client_address[0] if self.client_address else "")

        def _read_body_limited(self, limit: int) -> bytes | None:
            length = int(self.headers.get("Content-Length", 0) or 0)
            if length > limit:
                return None
            return self.rfile.read(length) if length else b""

        def _parse_json(self, body: bytes) -> dict:
            if not body:
                return {}
            try:
                data = json.loads(body.decode("utf-8"))
            except ValueError:
                raise FobError("bad_request", "请求体不是合法 JSON")
            if not isinstance(data, dict):
                raise FobError("bad_request", "JSON 请求体必须是对象")
            return data

        def _bearer_token(self) -> str:
            h = self.headers.get("Authorization", "")
            if h.startswith("Bearer "):
                return h[7:].strip()
            return ""

        def _multipart_files(self, body: bytes) -> list[dict]:
            """零依赖 multipart 解析（文件字段：filename 带 Content-Disposition）。"""
            import tempfile

            ctype = self.headers.get("Content-Type", "")
            if "boundary=" not in ctype:
                raise FobError("bad_request", "multipart 缺少 boundary")
            boundary = ctype.split("boundary=", 1)[1].strip().strip('"').encode()
            files: list[dict] = []
            parts = body.split(b"--" + boundary)
            with tempfile.TemporaryDirectory(prefix="fob-mp-") as td:
                for part in parts:
                    part = part.strip(b"\r\n")
                    if not part or part == b"--":
                        continue
                    if b"\r\n\r\n" not in part:
                        continue
                    head, content = part.split(b"\r\n\r\n", 1)
                    headers = head.decode("utf-8", errors="replace")
                    if "filename=" not in headers:
                        continue  # 普通字段（如 to=）
                    fname = headers.split("filename=", 1)[1].split("\r\n", 1)[0].strip().strip('"')
                    files.append({"filename": fname or "upload.bin", "content": content})
            return files

        # ── 路由 ────────────────────────────────────────────
        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

        def do_DELETE(self):
            self._route("DELETE")

        def _route(self, method: str) -> None:
            request_id = uuid.uuid4().hex[:12]
            started = time.perf_counter()
            parts = urlsplit(self.path)
            path = parts.path.rstrip("/") or "/"
            query = {k: v[0] for k, v in parse_qs(parts.query).items()}

            if path == "/health" and method == "GET":
                try:
                    payload = api.h_health({})
                except FobError as e:
                    self._send_error_obj(e, request_id)
                    return
                self._send_json(200, payload, request_id)
                return

            if not path.startswith("/api/"):
                self._send_json(404, {"error": {"code": "not_found", "message": "未知路径", "hint": ""}}, request_id)
                return

            ip = self._client_ip()
            allowed, retry_after = api.rate_limiter.check(ip)
            op = ROUTE_OP.get(path, "")
            if not allowed:
                self._audit(op, "anonymous", ip, path, 429, started, request_id)
                self._send_json(429, {
                    "error": {
                        "code": "rate_limited",
                        "message": "触发限流 / 防爆破退避",
                        "hint": f"{retry_after}s 后重试",
                        "retry_after_s": retry_after,
                    }
                }, request_id)
                return

            ctx_base = {
                "ip": ip,
                "headers": self.headers,
                "query": query,
                "request_id": request_id,
            }

            # 内部端点：仅 loopback + X-Fob-Internal
            if path.startswith("/api/auth/session"):
                self._handle_internal(path, method, ctx_base, started)
                return

            # Bearer 校验（/api/status 允许内部轮询免判权）
            internal_status = path == "/api/status" and api._internal_ok(self)
            principal = "anonymous"
            token_info = None
            if not internal_status:
                token = self._bearer_token()
                if not token:
                    err = FobError("unauthorized", "缺少 Bearer token")
                    api.rate_limiter.record_failure(ip)
                    self._audit(op, principal, ip, path, 401, started, request_id)
                    self._send_error_obj(err, request_id)
                    return
                auth_conn = auth.connect()
                try:
                    token_info = auth.verify_token(auth_conn, token)
                finally:
                    auth_conn.close()
                if token_info is None:
                    err = FobError("unauthorized", "token 无效或已撤销")
                    delay = api.rate_limiter.record_failure(ip)
                    self._audit(op, principal, ip, path, 401, started, request_id)
                    self._send_error_obj(err, request_id, retry_after=delay or None)
                    return
                principal = token_info["name"]
                if not op:
                    self._audit(op, principal, ip, path, 404, started, request_id)
                    self._send_json(404, {"error": {"code": "not_found", "message": "未知 API 路径", "hint": ""}}, request_id)
                    return
                if not auth.require_scope(token_info["scopes"], op):
                    err = FobError("forbidden", f"token scope 不足以执行 {op}")
                    self._audit(op, principal, ip, path, 403, started, request_id)
                    self._send_error_obj(err, request_id)
                    return
            elif not op and path != "/api/status":
                self._send_json(404, {"error": {"code": "not_found", "message": "未知 API 路径", "hint": ""}}, request_id)
                return
            api.rate_limiter.record_success(ip)

            # 请求体
            body = b""
            try:
                if method in ("POST", "DELETE"):
                    limit = ADD_LIMIT if path == "/api/add" else JSON_LIMIT
                    body = self._read_body_limited(limit)
                    if body is None:
                        raise FobError("payload_too_large", "请求体超过上限")
                self._req_body = body  # 缓存供审计提取查询词（specs/auth-and-audit）
            except FobError as e:
                self._audit(op, principal, ip, path, 413, started, request_id)
                self._send_error_obj(e, request_id)
                return

            ctx = dict(ctx_base)
            ctx["auth_conn"] = None
            try:
                if method == "POST":
                    if path == "/api/add" and "multipart/form-data" in self.headers.get("Content-Type", ""):
                        ctx["files"] = self._multipart_files(body)
                        ctx["json"] = {}
                    else:
                        ctx["json"] = self._parse_json(body)
                else:
                    ctx["json"] = {}
                ctx["tmp_dir"] = Path(tempfile.gettempdir())

                dispatch = {
                    ("GET", "/api/status"): api.h_status,
                    ("POST", "/api/search"): api.h_search,
                    ("GET", "/api/read"): api.h_read,
                    ("GET", "/api/render"): api.h_render,
                    ("GET", "/api/list"): api.h_list,
                    ("GET", "/api/tags"): api.h_tags,
                    ("GET", "/api/links"): api.h_links,
                    ("GET", "/api/backlinks"): api.h_backlinks,
                    ("GET", "/api/open"): api.h_open,
                    ("POST", "/api/add"): api.h_add,
                    ("POST", "/api/index"): api.h_index,
                }
                fn = dispatch.get((method, path))
                if fn is None:
                    self._send_json(404, {"error": {"code": "not_found", "message": "未知 API 路径", "hint": ""}}, request_id)
                    return
                result = fn(ctx)
                ms = int((time.perf_counter() - started) * 1000)
                if isinstance(result, tuple):
                    data, ctype = result
                    self._audit(op, principal, ip, path, 200, started, request_id)
                    self._send(200, data, content_type=ctype, request_id=request_id)
                else:
                    self._audit(op, principal, ip, path, 200, started, request_id)
                    self._send_json(200, result, request_id)
            except FobError as e:
                self._audit(op, principal, ip, path, http_status_for(e), started, request_id)
                self._send_error_obj(e, request_id)
            except Exception as e:  # 未预期异常：500 且不泄内部细节
                self._audit(op, principal, ip, path, 500, started, request_id)
                self._send_json(500, {"error": {"code": "internal", "message": f"{type(e).__name__}", "hint": ""}}, request_id)
            finally:
                if ctx.get("auth_conn") is not None:
                    ctx["auth_conn"].close()

        def _handle_internal(self, path: str, method: str, ctx_base: dict, started: float) -> None:
            request_id = ctx_base["request_id"]
            ip = ctx_base["ip"]
            if not api._internal_ok(self):
                self._send_json(403, {"error": {"code": "forbidden", "message": "内部端点仅限 loopback + X-Fob-Internal", "hint": ""}}, request_id)
                return
            if path == "/api/auth/session" and method == "POST":
                body = self._read_body_limited(JSON_LIMIT) or b""
                try:
                    ctx = {**ctx_base, "json": self._parse_json(body), "auth_conn": auth.connect()}
                    payload = api.h_session_create(ctx)
                    self._audit("auth:session:create", payload.get("principal") or payload.get("sid", "")[:8], ip, path, 200, started, request_id)
                    self._send_json(200, payload, request_id)
                except FobError as e:
                    self._audit("auth:session:create", "anonymous", ip, path, http_status_for(e), started, request_id)
                    self._send_error_obj(e, request_id)
                return
            if path.startswith("/api/auth/session/"):
                sid = path[len("/api/auth/session/"):]
                if method == "GET":
                    conn = auth.connect()
                    try:
                        info = api.h_session_get({**ctx_base, "auth_conn": conn}, sid)
                    finally:
                        conn.close()
                    if info is None:
                        self._send_json(404, {"error": {"code": "not_found", "message": "会话不存在或已失效", "hint": ""}}, request_id)
                    else:
                        self._audit("auth:session:check", f"session:{sid[:8]}", ip, path, 200, started, request_id)
                        self._send_json(200, info, request_id)
                    return
                if method == "DELETE":
                    conn = auth.connect()
                    try:
                        ok = api.h_session_delete({**ctx_base, "auth_conn": conn}, sid)
                    finally:
                        conn.close()
                    self._audit("auth:session:revoke", f"session:{sid[:8]}", ip, path, 204 if ok else 404, started, request_id)
                    if ok:
                        self._send(204, b"", request_id=request_id)
                    else:
                        self._send_json(404, {"error": {"code": "not_found", "message": "会话不存在", "hint": ""}}, request_id)
                    return
            self._send_json(404, {"error": {"code": "not_found", "message": "未知内部端点", "hint": ""}}, request_id)

        def _search_query_from_body(self) -> str:
            """从已读请求体提取 search 查询词（仅定位用途，供审计 arg）。"""
            body = getattr(self, "_req_body", b"")
            if not body:
                return ""
            try:
                data = json.loads(body.decode("utf-8"))
            except ValueError:
                return ""
            if isinstance(data, dict):
                q = data.get("query")
                if isinstance(q, str) and q.strip():
                    return q.strip()
            return ""

        def _audit_arg(self, op: str, path: str) -> str:
            """审计 arg：URL query string 优先；search 并入 POST body 查询词。

            只记定位信息（查询词 / 资源标识），不记 Bearer token 与任何响应
            片段文本（specs/auth-and-audit「审计可读且不泄密」）。
            """
            arg = path
            qs = urlsplit(self.path).query
            if qs:
                arg = f"{path}?{qs}"
            if op == "search":
                query = self._search_query_from_body()
                if query:
                    sep = "&" if "?" in arg else "?"
                    arg = f"{arg}{sep}q={query}"
            return arg

        def _audit(self, op: str, principal: str, ip: str, path: str, status: int,
                   started: float, request_id: str) -> None:
            try:
                audit.append(
                    auth.default_state_db(),
                    op=op or path,
                    principal=principal,
                    ip=ip,
                    arg=self._audit_arg(op, path),
                    status=status,
                    ms=int((time.perf_counter() - started) * 1000),
                    request_id=request_id,
                )
            except OSError:
                pass

    return Handler


def start_server(api: FobAPI, host: str = "127.0.0.1", port: int = 27124) -> tuple[ThreadingHTTPServer, threading.Thread]:
    handler = make_handler(api)
    server = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, name="fob-api", daemon=True)
    thread.start()
    return server, thread


def serve(root: Path | None, host: str | None = None, port: int | None = None) -> None:
    """阻塞运行 API 服务（由 systemd 托管）。盘离线也照常启动。"""
    scfg = config.load_server()
    host = host or (scfg.get("api") or {}).get("host", "127.0.0.1")
    port = port or int((scfg.get("api") or {}).get("port", 27124))
    api = FobAPI(root)
    api.start_watcher()
    handler = make_handler(api)
    server = ThreadingHTTPServer((host, port), handler)
    print(json.dumps({"ok": True, "listening": f"{host}:{port}", "root": str(root)}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        api.stop_watcher()
        server.server_close()
