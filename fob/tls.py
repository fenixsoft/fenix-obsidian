"""TLS：`fob init --server` 生成自签证书（4 个 SAN、10 年），客户端按 SHA-256 指纹固定校验。"""

from __future__ import annotations

import hashlib
import http.client
import ssl
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from .errors import FobError

SAN_HOSTS = ("home.icyfenix.cn", "server.icyfenix.cn", "127.0.0.1", "localhost")
CERT_DAYS = 3650


def generate_self_signed(tls_dir: Path, hosts: tuple[str, ...] = SAN_HOSTS) -> dict:
    """生成自签证书与私钥到 tls_dir（已存在则跳过，绝不覆盖）。返回 cert/key/指纹。"""
    cert = tls_dir / "cert.pem"
    key = tls_dir / "key.pem"
    if cert.is_file() and key.is_file():
        return {"cert": str(cert), "key": str(key), "fingerprint": fingerprint_of(cert), "created": False}
    tls_dir.mkdir(parents=True, exist_ok=True)
    san = ",".join(
        (f"IP:{h}" if h.replace(".", "").isdigit() else f"DNS:{h}") for h in hosts
    )
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048",
            "-keyout", str(key), "-out", str(cert),
            "-days", str(CERT_DAYS), "-nodes",
            "-subj", f"/CN={hosts[0]}",
            "-addext", f"subjectAltName={san}",
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    for p in (cert, key):
        p.chmod(0o600)
    return {"cert": str(cert), "key": str(key), "fingerprint": fingerprint_of(cert), "created": True}


def fingerprint_of(cert_path: Path) -> str:
    """证书 DER 的 SHA-256，形如 sha256:hex。"""
    der = subprocess.run(
        ["openssl", "x509", "-in", str(cert_path), "-outform", "DER"],
        check=True,
        capture_output=True,
        timeout=30,
    ).stdout
    return "sha256:" + hashlib.sha256(der).hexdigest()


def _unverified_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # 校验靠指纹固定，不依赖 CA 链
    return ctx


def check_pin(conn: http.client.HTTPConnection, pin: str) -> None:
    """握手完成后校验对端证书指纹；不匹配立即断开（不发送任何应用数据）。"""
    sock = getattr(conn, "sock", None)
    if sock is None:
        raise FobError("pin_mismatch", "连接未建立，无法校验证书指纹", "检查远端地址与网络", exit_code=2)
    der = sock.getpeercert(binary_form=True)
    actual = "sha256:" + hashlib.sha256(der).hexdigest()
    if pin and actual != pin:
        conn.close()
        raise FobError(
            "pin_mismatch",
            f"远端证书指纹不匹配：期望 {pin}，实际 {actual}",
            "若服务器确实换了证书，用 fob config set remote 重新固定指纹",
            exit_code=2,
        )


def pinned_request(
    url: str,
    method: str = "GET",
    path: str | None = None,
    token: str | None = None,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    pin: str = "",
    timeout: float = 15.0,
) -> tuple[int, bytes]:
    """带指纹校验的 HTTPS 请求。校验失败抛 pin_mismatch，且 token 不会发出。

    指纹校验在发送任何请求字节之前完成——保证「指纹不匹配时不发送 token」。
    """
    u = urlsplit(url if "://" in url else "https://" + url)
    host, port = u.hostname, u.port or 443
    scheme = (u.scheme or "https").lower()
    if scheme == "http":
        # 明文 HTTP 仅用于本机测试 / 开发；生产经网关 TLS
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        try:
            hdrs = dict(headers or {})
            if token:
                hdrs.setdefault("Authorization", f"Bearer {token}")
            if body is not None:
                hdrs.setdefault("Content-Type", "application/json")
            req_path = path if path is not None else (u.path or "/")
            conn.request(method, req_path, body=body, headers=hdrs)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            try:
                conn.close()
            except OSError:
                pass
    conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=_unverified_context())
    try:
        conn.connect()
        # 此时 TCP+TLS 已握手；先校验指纹，不匹配则抛错（token 不会发出）
        if pin:
            check_pin(conn, pin)
        hdrs = dict(headers or {})
        if token:
            hdrs.setdefault("Authorization", f"Bearer {token}")
        if body is not None:
            hdrs.setdefault("Content-Type", "application/json")
        req_path = path if path is not None else (u.path or "/")
        conn.request(method, req_path, body=body, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        return resp.status, data
    finally:
        try:
            conn.close()
        except OSError:
            pass
