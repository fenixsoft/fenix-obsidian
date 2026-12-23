"""远端模式薄客户端：HTTPS + 指纹固定 + Bearer；与本地引擎同构的 JSON 输出。

服务端响应不含 _mode；本客户端补 `_mode: "remote"`。
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode, quote

from ..errors import FobError
from ..tls import pinned_request

JSON_LIMIT = 1 << 20


def _q(params: dict) -> str:
    clean = {k: v for k, v in params.items() if v is not None}
    return urlencode(clean, quote_via=quote)


class RemoteClient:
    def __init__(self, url: str, token: str, pin: str = ""):
        self.url = url.rstrip("/")
        self.token = token
        self.pin = pin or ""

    def _request(self, method: str, path: str, body: bytes | None = None,
                 headers: dict | None = None, expect_json: bool = True):
        status, data = pinned_request(
            self.url, method, path, token=self.token, body=body, headers=headers, pin=self.pin,
        )
        if expect_json:
            try:
                payload = json.loads(data.decode("utf-8")) if data else {}
            except ValueError:
                raise FobError("remote_error", f"远端返回非 JSON（HTTP {status}）", "确认 remote.url 指向网关")
            return status, payload
        return status, data

    def _ok_json(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None) -> dict:
        status, payload = self._request(method, path, body, headers)
        if status >= 400:
            if isinstance(payload, dict) and "error" in payload:
                err = payload["error"]
                raise FobError(err.get("code", "remote_error"), err.get("message", f"HTTP {status}"), err.get("hint", ""))
            raise FobError("remote_error", f"远端 HTTP {status}", "检查网关与 API 服务状态")
        return payload

    # ── 命令面 ──────────────────────────────────────────────────────
    def search(self, query: str, limit: int | None = None, ext: str | None = None,
               path: str | None = None, tag: str | None = None, mode: str | None = None,
               group_by_doc: bool = False, full: bool = False) -> dict:
        payload = {"query": query, "mode": mode or "auto", "group_by_doc": group_by_doc, "full": full}
        if limit is not None:
            payload["limit"] = limit
        if ext:
            payload["ext"] = ext
        if path:
            payload["path"] = path
        if tag:
            payload["tag"] = tag
        return self._ok_json("POST", "/api/search", body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def read(self, relpath: str, page=None, slide=None, section=None, passage=None,
             lines=None, max_chars=None) -> dict:
        params = {"relpath": relpath, "page": page, "slide": slide, "section": section,
                  "passage": passage, "lines": lines, "max_chars": max_chars}
        return self._ok_json("GET", "/api/read?" + _q(params))

    def render(self, relpath: str, page=None, slide=None, out: Path | None = None, dpi: int = 150) -> dict:
        status, data = self._request("GET", "/api/render?" + _q(
            {"relpath": relpath, "page": page, "slide": slide, "dpi": dpi}), expect_json=False)
        if status >= 400:
            try:
                err = json.loads(data.decode("utf-8"))
                e = err.get("error", {})
                raise FobError(e.get("code", "remote_error"), e.get("message", f"HTTP {status}"), e.get("hint", ""))
            except ValueError:
                raise FobError("remote_error", f"渲染失败：HTTP {status}")
        if out is None:
            raise FobError("bad_request", "render 需要 --out 输出路径")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return {"ok": True, "out": str(out), "bytes": len(data)}

    def list(self, ext=None, path=None, tag=None, limit=100, sort="mtime") -> dict:
        return self._ok_json("GET", "/api/list?" + _q(
            {"ext": ext, "path": path, "tag": tag, "limit": limit, "sort": sort}))

    def tags(self) -> dict:
        return self._ok_json("GET", "/api/tags")

    def links(self, relpath: str) -> dict:
        return self._ok_json("GET", "/api/links?" + _q({"relpath": relpath}))

    def backlinks(self, relpath: str) -> dict:
        return self._ok_json("GET", "/api/backlinks?" + _q({"relpath": relpath}))

    def open(self, relpath: str) -> dict:
        payload = self._ok_json("GET", "/api/open?" + _q({"relpath": relpath}))
        # 远端深链以网关 public URL（remote.url）为基；vault_id 缺失时退回 vault 名
        vault_id = payload.get("vault_id") or ""
        url = f"{self.url}/vault/{vault_id}/{relpath}"
        return {"url": url, "vault_id": vault_id or None}

    def add(self, source: Path | None = None, to: str = "00-Inbox",
            title: str | None = None, text: str | None = None) -> dict:
        if text is not None:
            payload = {"text": text, "title": title, "to": to}
            return self._ok_json("POST", "/api/add",
                                 body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        if source is None:
            raise FobError("bad_request", "add 需要文件 / 目录参数，或 --text")
        src = Path(source).expanduser()
        files = sorted(p for p in (src.rglob("*") if src.is_dir() else [src]) if p.is_file())
        if not files:
            raise FobError("not_found", f"源不存在或为空：{src}")
        boundary = "fobclientboundary42"
        parts: list[bytes] = []
        for f in files:
            parts.append(
                (
                    f"--{boundary}\r\n"
                    f"Content-Disposition: form-data; name=\"file\"; filename=\"{f.name}\"\r\n"
                    f"Content-Type: application/octet-stream\r\n\r\n"
                ).encode("utf-8")
                + f.read_bytes()
                + b"\r\n"
            )
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(parts)
        result = self._ok_json("POST", "/api/add", body=body,
                               headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        # 补齐每个文件的去重信息（服务端只返回聚合结果）
        return result

    def index(self, rebuild: bool = False) -> dict:
        return self._ok_json("POST", "/api/index",
                             body=json.dumps({"rebuild": rebuild}).encode("utf-8"))

    def status(self) -> dict:
        return self._ok_json("GET", "/api/status")
