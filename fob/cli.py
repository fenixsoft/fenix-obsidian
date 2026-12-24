"""fob CLI：命令面、模式选择（auto/local/remote）、默认 JSON 输出。

约定：
- 默认 stdout 输出 JSON；--text 输出人类可读形态。
- 错误统一 {"error": {"code","message","hint"}}，输出到 stdout；退出码 0/1/2。
- 数据类命令均有本地与远端两种模式，JSON 同构（远端多一个顶层 _mode 字段）。
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path

from . import __version__, config, init as init_mod, paths, tls
from . import read as read_mod
from .errors import FobError, EXIT_UNAVAILABLE, not_configured

# 命令注册表：name -> dict(setup=fn(sub), handler=fn(args)->dict)
COMMANDS: dict[str, dict] = {}


# ── 输出 ────────────────────────────────────────────────────────────
def emit_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def emit_text(payload: dict) -> None:
    """人类可读形态：hits 走表格，其余走 key: value 行。"""
    if isinstance(payload, dict) and "hits" in payload:
        for h in payload.get("hits", []):
            loc = h.get("locator") or {}
            print(f"[{h.get('rank')}] {h.get('relpath')} {json.dumps(loc, ensure_ascii=False)}")
            print(f"    {h.get('snippet', '')}")
        return
    for key, value in payload.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for k2, v2 in value.items():
                print(f"  {k2}: {v2}")
        else:
            print(f"{key}: {value}")


# ── 模式选择 ────────────────────────────────────────────────────────
def resolve_mode(cfg: dict, force: str | None) -> tuple[str, Path | None]:
    """返回 (mode, local_root)；远端模式 root 为 None。不可用即抛 FobError。"""
    mode = force or cfg.get("mode") or "auto"
    if mode not in ("auto", "local", "remote"):
        mode = "auto"
    remote = cfg.get("remote") or {}
    remote_ready = bool(remote.get("url")) and bool(remote.get("token"))
    if mode == "auto":
        root = paths.find_local_root(cfg)
        if root is not None:
            return "local", root
        if remote_ready:
            return "remote", None
        raise not_configured()
    if mode == "local":
        root = paths.find_local_root(cfg)
        if root is None:
            vp = (cfg.get("vault") or {}).get("path") or "未配置"
            raise FobError(
                "disk_offline",
                "资料盘未找到",
                f"未在配置路径（{vp}）与常见挂载点发现 .fob-disk 标记；插入 USB 盘后重试",
            )
        return "local", root
    # remote
    if not remote_ready:
        raise not_configured(
            "强制远端模式但 remote.url / remote.token 未配置",
            hint="执行 fob config set remote --url <URL> --token <TOKEN> [--pin sha256:…]",
        )
    return "remote", None


# ── status ──────────────────────────────────────────────────────────
def _port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _services_status() -> dict | None:
    scfg = config.load_server()
    if not scfg:
        return None
    out = {}
    for name, key in (("api", "api"), ("gateway", "gateway"), ("viewer", "viewer")):
        host = (scfg.get(key) or {}).get("host", "127.0.0.1")
        port = (scfg.get(key) or {}).get("port")
        out[name] = bool(port) and _port_open(host, int(port))
    return out


def _embeddings_status(root: Path | None) -> str:
    import os

    if os.environ.get("FENIX_OBSIDIAN_EMBED_MODEL", "").lower() == "none":
        return "disabled"
    if root is not None:
        db = root / "index" / "fob.sqlite"
        if db.is_file():
            from .index import store

            conn = store.connect(db)
            try:
                val = store.get_meta(conn, "embeddings")
                if val:
                    return "enabled" if val != "disabled" else "disabled"
            finally:
                conn.close()
        dcfg = config.load_disk(root)
        enabled = (dcfg.get("index") or {}).get("embeddings", {}).get("enabled", True)
        return "enabled" if enabled else "disabled"
    return "enabled"


def _status_local(cfg: dict) -> dict:
    root = paths.find_local_root(cfg)
    st: dict = {
        "ok": False,
        "mode": "local",
        "disk": "missing",
        "root": None,
        "vault": None,
        "pending_changes": None,
        "remote": None,
        "embeddings": None,
        "services": _services_status(),
        "hint": None,
    }
    if root is not None:
        from .index import store, sync

        db = root / "index" / "fob.sqlite"
        marker = paths.read_marker(root)
        vault_name = marker.get("vault") or config.load_disk(root).get("vault")
        st.update(
            ok=True,
            disk="ok",
            root=str(root),
            vault=vault_name,
            embeddings=_embeddings_status(root),
        )
        if db.is_file():
            conn = store.connect(db)
            try:
                vault_dir = root / "vaults" / (vault_name or "")
                st["pending_changes"] = sync.count_pending(vault_dir, conn)
            finally:
                conn.close()
        else:
            st["hint"] = "索引尚未建立；执行 fob index 建库"
    else:
        vp = (cfg.get("vault") or {}).get("path")
        st["hint"] = (
            f"未发现资料盘。插入 USB 盘，或 fob config set vault-path <挂载点>（当前 vault.path: {vp or '未配置'}）"
        )
    # 自动模式下盘缺失但远端可用时，注明远端可回退
    remote = cfg.get("remote") or {}
    if remote.get("url") and remote.get("token"):
        st["remote"] = "configured"
    return st


def _status_remote(cfg: dict) -> dict:
    remote = cfg.get("remote") or {}
    url = remote.get("url", "")
    token = remote.get("token", "")
    pin = remote.get("pin", "") or ""
    st: dict = {
        "ok": False,
        "mode": "remote",
        "disk": None,
        "root": None,
        "vault": None,
        "pending_changes": None,
        "remote": "unreachable",
        "embeddings": None,
        "services": _services_status(),
        "hint": None,
    }
    try:
        code, body = tls.pinned_request(url, "GET", "/api/status", token=token, pin=pin)
        if code == 200:
            data = json.loads(body.decode("utf-8"))
            st["remote"] = "ok"
            st["ok"] = True
            for k in ("disk", "root", "vault", "pending_changes", "embeddings"):
                if k in data:
                    st[k] = data[k]
        elif code == 401:
            st["remote"] = "unauthorized"
            st["hint"] = "token 无效或已撤销；在服务器上执行 fob token create 重新签发"
        else:
            st["hint"] = f"远端返回 HTTP {code}"
    except FobError as e:
        st["remote"] = e.code  # pin_mismatch 等可直接作为状态值
        st["hint"] = e.message + ("；" + e.hint if e.hint else "")
    except OSError as e:
        st["hint"] = f"远端不可达：{e}"
    return st


def _cmd_status(args) -> dict:
    cfg = config.load_machine()
    force = "local" if args.local else ("remote" if args.remote else None)
    remote = cfg.get("remote") or {}
    remote_ready = bool(remote.get("url")) and bool(remote.get("token"))
    mode = force or cfg.get("mode") or "auto"
    if mode not in ("auto", "local", "remote"):
        mode = "auto"
    local_root = paths.find_local_root(cfg)
    if mode == "remote" or (mode == "auto" and local_root is None and remote_ready):
        if force == "remote" and not remote_ready:
            raise not_configured(
                "强制远端模式但 remote.url / remote.token 未配置",
                hint="执行 fob config set remote --url <URL> --token <TOKEN> [--pin sha256:…]",
            )
        return _status_remote(cfg)
    # auto 模式下既无盘也无远端：
    # 配置了 vault.path（标记缺失）→ 照常报告 disk missing（退出码 0）；
    # 完全未配置（无 vault.path、无远端、挂载点扫描也未发现盘）→ not_configured。
    # 只 init --disk 未写配置的全新机器靠挂载点扫描命中盘，MUST NOT 落到 not_configured。
    if (
        mode == "auto"
        and local_root is None
        and not (cfg.get("vault") or {}).get("path")
        and not remote_ready
    ):
        raise not_configured()
    return _status_local(cfg)


def _setup_status(sub) -> None:
    p = sub.add_parser("status", help="报告盘 / 待增量 / 远端可达性 / embeddings / 服务端口")
    p.set_defaults(handler=_cmd_status)
    d = sub.add_parser("doctor", help="同 status（健康体检别名）")
    d.set_defaults(handler=_cmd_status)


# ── init ────────────────────────────────────────────────────────────
def _cmd_init(args) -> dict:
    if args.server:
        return init_mod.init_server()
    if not args.disk or not args.name:
        raise FobError("bad_request", "init 需要 --disk <挂载点> --name <vault>（或 --server）", "示例：fob init --disk /mnt/usb-1tb --name fenix")
    mount = Path(args.disk).expanduser()
    if not mount.is_dir():
        raise FobError("bad_request", f"挂载点不存在：{mount}", "确认盘已插入并挂载")
    return init_mod.init_disk(mount, args.name)


def _setup_init(sub) -> None:
    p = sub.add_parser("init", help="初始化盘级布局（--disk）或服务器证书与配置（--server）")
    p.add_argument("--disk", help="USB 挂载点，如 /mnt/usb-1tb")
    p.add_argument("--name", help="vault 名称")
    p.add_argument("--server", action="store_true", help="初始化服务器：自签证书 + internal_secret + server.yaml")
    p.set_defaults(handler=_cmd_init)


# ── config ──────────────────────────────────────────────────────────
def _cmd_config(args) -> dict:
    if args.op == "show":
        return config.machine_for_display(config.load_machine())
    if args.op == "path":
        return {"machine": str(config.machine_path()), "server": str(config.server_path())}
    if args.op == "set":
        value = getattr(args, "value", None) or getattr(args, "value_pos", None)
        if args.what == "remote":
            if not (args.url and args.token):
                raise FobError("bad_request", "config set remote 需要 --url 与 --token", "示例：fob config set remote --url https://home.icyfenix.cn:27123 --token fob_… --pin sha256:…")
            p = config.set_remote(args.url, args.token, args.pin)
            return {"ok": True, "path": str(p), "set": ["remote.url", "remote.token"] + (["remote.pin"] if args.pin else [])}
        if args.what == "mode":
            if value not in ("auto", "local", "remote"):
                raise FobError("bad_request", "mode 只能是 auto | local | remote")
            cfg = config.load_machine()
            cfg["mode"] = value
            config.save_machine(cfg)
            return {"ok": True, "mode": value}
        if args.what == "vault-path":
            if not value:
                raise FobError("bad_request", "config set vault-path 需要 <挂载点或盘根目录>", "示例：fob config set vault-path /mnt/usb-1tb")
            cfg = config.load_machine()
            cfg.setdefault("vault", {})["path"] = value
            config.save_machine(cfg)
            return {"ok": True, "vault.path": value}
    raise FobError("bad_request", f"未知的 config 操作：{args.op} {getattr(args, 'what', '')}", "支持：config show | config path | config set remote|mode|vault-path")


def _setup_config(sub) -> None:
    p = sub.add_parser("config", help="机器级配置：show / path / set")
    sp = p.add_subparsers(dest="op", required=True)
    sp.add_parser("show", help="显示配置（token 掩码）").set_defaults(handler=_cmd_config)
    sp.add_parser("path", help="显示配置文件路径").set_defaults(handler=_cmd_config)
    ps = sp.add_parser("set", help="写入配置")
    ps.add_argument("what", choices=["remote", "mode", "vault-path"])
    ps.add_argument("value_pos", nargs="?", help="mode / vault-path 的位置参数写法")
    ps.add_argument("--url")
    ps.add_argument("--token")
    ps.add_argument("--pin")
    ps.add_argument("--value")
    ps.set_defaults(handler=_cmd_config)


# ── index ───────────────────────────────────────────────────────────
def _cmd_index(args) -> dict:
    import time as _time

    from .index import store, sync

    kind, a, b, c = _local_context(args, needs_sync=False)
    if kind == "remote":
        result = a.index(rebuild=args.rebuild)
        result["_mode"] = "remote"
        return result
    root = a
    db = root / "index" / "fob.sqlite"
    conn = store.create_db(db)
    try:
        embedder = sync.ensure_embedder(root, conn)
        t0 = _time.perf_counter()
        stats = sync.sync_disk(root, conn, embedder=embedder, rebuild=args.rebuild)
        stats["took_ms"] = int((_time.perf_counter() - t0) * 1000)
        return {"ok": True, "stats": stats, "_mode": "local"}
    finally:
        conn.close()


def _setup_index(sub) -> None:
    p = sub.add_parser("index", help="增量 / 全量（--rebuild）索引；--watch 常驻轮询")
    p.add_argument("--rebuild", action="store_true", help="删除并重建全部表与索引")
    p.add_argument("--watch", action="store_true", help="常驻轮询模式（服务端）")
    p.set_defaults(handler=_cmd_index)


# ── 检索与读取（本地引擎 / 远端薄客户端双模式，JSON 同构）──────────
def _local_context(args, needs_sync: bool = True):
    """解析命令上下文，返回 (kind, a, b, c)：

    - local:  ("local", root, vault_dir, conn)
    - remote: ("remote", RemoteClient, machine_cfg, None)
    """
    from .index import store, sync
    from . import paths as _paths
    from .errors import disk_offline, needs_index
    from .serve.remote import RemoteClient

    cfg = config.load_machine()
    force = "local" if args.local else ("remote" if args.remote else None)
    mode, root = resolve_mode(cfg, force)
    if mode == "remote":
        remote = cfg.get("remote") or {}
        client = RemoteClient(remote.get("url", ""), remote.get("token", ""), remote.get("pin", "") or "")
        return "remote", client, cfg, None
    if not (root / ".fob-disk").is_file():
        raise disk_offline(str(root))
    db = root / "index" / "fob.sqlite"
    conn = store.create_db(db)
    vault_name = _paths.read_marker(root).get("vault") or config.load_disk(root).get("vault") or ""
    vault_dir = root / "vaults" / vault_name
    if needs_sync:
        ok, n = sync.ensure_ready(root, conn)
        if not ok:
            conn.close()
            raise needs_index(n)
    return "local", root, vault_dir, conn


def _remote_unavailable() -> FobError:
    return FobError(
        "remote_unavailable",
        "该命令的远端模式需要服务器端 API（fob serve）",
        "在服务器本机执行，或部署 fob serve 后重试",
    )


def _parse_lines(value: str | None):
    if not value:
        return None
    try:
        a, b = value.split("-", 1)
        return int(a), int(b)
    except ValueError:
        raise FobError("bad_request", "--lines 形如 10-20")


def _cmd_search(args) -> dict:
    from .index import sync
    from .search import pipeline

    kind, a, b, c = _local_context(args, needs_sync=not args.no_sync)
    if kind == "remote":
        result = a.search(
            args.query, limit=args.limit, ext=args.ext, path=args.path, tag=args.tag,
            mode=args.mode, group_by_doc=args.group_by_doc, full=args.full,
        )
        result["_mode"] = "remote"
        return result
    root, vault_dir, conn = a, b, c
    try:
        embedder = sync.ensure_embedder(root, conn)
        result = pipeline.search(
            conn,
            args.query,
            limit=args.limit,
            ext=args.ext,
            path=args.path,
            tag=args.tag,
            mode=args.mode,
            group_by_doc=args.group_by_doc,
            full=args.full,
            embedder=embedder,
            open_url_fn=read_mod.make_open_url_fn(root, "local"),
        )
        result["_mode"] = "local"
        return result
    finally:
        conn.close()


def _setup_search(sub) -> None:
    p = sub.add_parser("search", help="混合检索：词法 + trigram + 向量（RRF 融合）")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--ext", help="按扩展名过滤，如 pdf,pptx")
    p.add_argument("--path", help="按 relpath 前缀过滤")
    p.add_argument("--tag", help="按标签过滤（frontmatter tags 或正文 #标签）")
    p.add_argument("--mode", choices=["auto", "lexical", "hybrid"], default="auto")
    p.add_argument("--group-by-doc", action="store_true")
    p.add_argument("--full", action="store_true", help="附完整段落 text")
    p.add_argument("--no-sync", action="store_true", help="跳过检索前的有界增量同步")
    p.set_defaults(handler=_cmd_search)


def _cmd_read(args) -> dict:
    kind, a, b, c = _local_context(args, needs_sync=False)
    if kind == "remote":
        result = a.read(args.relpath, page=args.page, slide=args.slide, section=args.section,
                        passage=args.passage, lines=args.lines, max_chars=args.max_chars)
        result["_mode"] = "remote"
        return result
    vault_dir, conn = b, c
    try:
        result = read_mod.read_content(
            vault_dir,
            args.relpath,
            page=args.page,
            slide=args.slide,
            section=args.section,
            passage_no=args.passage,
            lines=_parse_lines(args.lines),
            max_chars=args.max_chars,
            conn=conn,
        )
        result["_mode"] = "local"
        return result
    finally:
        conn.close()


def _setup_read(sub) -> None:
    p = sub.add_parser("read", help="从原文件按定位读取正文（不依赖索引）")
    p.add_argument("relpath")
    p.add_argument("--page", type=int)
    p.add_argument("--slide", type=int)
    p.add_argument("--section")
    p.add_argument("--passage", type=int, help="索引中第 K 段（1 起）")
    p.add_argument("--lines", help="纯文本行区间，如 10-20")
    p.add_argument("--max-chars", type=int)
    p.set_defaults(handler=_cmd_read)


def _cmd_render(args) -> dict:
    kind, a, b, c = _local_context(args, needs_sync=False)
    out = Path(args.out).expanduser()
    if kind == "remote":
        result = a.render(args.relpath, page=args.page, slide=args.slide, out=out)
        result["_mode"] = "remote"
        return result
    vault_dir, conn = b, c
    try:
        return read_mod.render_page(vault_dir, args.relpath, args.page, out, slide=args.slide)
    finally:
        conn.close()


def _setup_render(sub) -> None:
    p = sub.add_parser("render", help="把 PDF 页 / PPTX 幻灯片渲成 PNG")
    p.add_argument("relpath")
    p.add_argument("--page", type=int)
    p.add_argument("--slide", type=int)
    p.add_argument("--out", required=True, help="输出 PNG 路径")
    p.add_argument("--dpi", type=int, default=150)
    p.set_defaults(handler=_cmd_render)


def _cmd_list(args) -> dict:
    kind, a, b, c = _local_context(args, needs_sync=not args.no_sync)
    if kind == "remote":
        result = a.list(ext=args.ext, path=args.path, tag=args.tag, limit=args.limit, sort=args.sort)
        result["_mode"] = "remote"
        return result
    conn = c
    try:
        result = read_mod.list_docs(conn, ext=args.ext, path=args.path, tag=args.tag,
                                    limit=args.limit, sort=args.sort)
        result["_mode"] = "local"
        return result
    finally:
        conn.close()


def _setup_list(sub) -> None:
    p = sub.add_parser("list", help="列出已索引文件")
    p.add_argument("--ext")
    p.add_argument("--path")
    p.add_argument("--tag")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--sort", choices=["mtime", "title"], default="mtime")
    p.add_argument("--no-sync", action="store_true")
    p.set_defaults(handler=_cmd_list)


def _cmd_tags(args) -> dict:
    kind, a, b, c = _local_context(args)
    if kind == "remote":
        result = a.tags()
        result["_mode"] = "remote"
        return result
    conn = c
    try:
        result = read_mod.collect_tags(conn)
        result["_mode"] = "local"
        return result
    finally:
        conn.close()


def _setup_tags(sub) -> None:
    sub.add_parser("tags", help="统计 frontmatter tags 与正文 #标签").set_defaults(handler=_cmd_tags)


def _cmd_links(args) -> dict:
    kind, a, b, c = _local_context(args)
    if kind == "remote":
        return {**a.links(args.relpath), "_mode": "remote"}
    conn = c
    try:
        return read_mod.links_of(conn, args.relpath)
    finally:
        conn.close()


def _setup_links(sub) -> None:
    p = sub.add_parser("links", help="笔记的出链（wikilink）")
    p.add_argument("relpath")
    p.set_defaults(handler=_cmd_links)


def _cmd_backlinks(args) -> dict:
    kind, a, b, c = _local_context(args)
    if kind == "remote":
        return {**a.backlinks(args.relpath), "_mode": "remote"}
    conn = c
    try:
        return read_mod.backlinks_of(conn, args.relpath)
    finally:
        conn.close()


def _setup_backlinks(sub) -> None:
    p = sub.add_parser("backlinks", help="笔记的反链（wikilink）")
    p.add_argument("relpath")
    p.set_defaults(handler=_cmd_backlinks)


def _cmd_open(args) -> dict:
    from . import paths as _paths
    from .serve.remote import RemoteClient

    cfg = config.load_machine()
    force = "local" if args.local else ("remote" if args.remote else None)
    mode, root = resolve_mode(cfg, force)
    if mode == "remote":
        remote = cfg.get("remote") or {}
        client = RemoteClient(remote.get("url", ""), remote.get("token", ""), remote.get("pin", "") or "")
        result = client.open(args.relpath)
        result["_mode"] = "remote"
        return result
    vault_name = _paths.read_marker(root).get("vault") or ""
    result = {
        "url": read_mod.open_url(root, args.relpath, "local"),
        # registry.json 缺失/无匹配时回退盘名，与 serve/api._vault_id 行为一致
        "vault_id": read_mod.find_vault_id(root, vault_name) or vault_name,
    }
    result["_mode"] = "local"
    return result


def _setup_open(sub) -> None:
    p = sub.add_parser("open", help="输出查看器深链 URL")
    p.add_argument("relpath")
    p.add_argument("--page", type=int)
    p.set_defaults(handler=_cmd_open)


def _cmd_add(args) -> dict:
    import time as _time

    from .index import store, sync

    kind, a, b, c = _local_context(args, needs_sync=False)
    if kind == "remote":
        result = a.add(
            source=Path(args.source).expanduser() if args.source else None,
            to=args.to or "00-Inbox",
            title=args.title,
            text=args.text,
        )
        result["_mode"] = "remote"
        return result
    root, conn = a, c
    try:
        def sync_fn():
            embedder = sync.ensure_embedder(root, conn)
            t0 = _time.perf_counter()
            stats = sync.sync_disk(root, conn, embedder=embedder)
            stats["took_ms"] = int((_time.perf_counter() - t0) * 1000)
            return stats

        result = read_mod.add_to_vault(
            root, conn,
            source=Path(args.source).expanduser() if args.source else None,
            to=args.to or "00-Inbox",
            title=args.title,
            text=args.text,
            sync_fn=sync_fn,
        )
        result["_mode"] = "local"
        return result
    finally:
        conn.close()


def _setup_add(sub) -> None:
    p = sub.add_parser("add", help="把文件 / 目录拷入 vault（sha256 去重），或 --text 直接写笔记")
    p.add_argument("source", nargs="?", help="文件或目录")
    p.add_argument("--to", help="vault 内目标目录，默认 00-Inbox")
    p.add_argument("--title", help="笔记标题（--text 模式）")
    p.add_argument("--text", help="直接写一条 md 笔记")
    p.set_defaults(handler=_cmd_add)


# ── token / session / audit（服务器本机命令，不经 API 暴露）──────────
def _auth_conn():
    from . import auth

    return auth.connect()


def _cmd_token(args) -> dict:
    from . import audit, auth

    conn = _auth_conn()
    try:
        if args.op == "create":
            if not args.name:
                raise FobError("bad_request", "token create 需要 --name <设备名>")
            try:
                token = auth.create_token(conn, args.name, args.scopes or "search,read", args.ttl)
            except ValueError as e:
                raise FobError("conflict", str(e))
            state_db = auth.default_state_db()
            remote = config.load_machine().get("remote") or {}
            url = args.url or remote.get("url") or "https://home.icyfenix.cn:27123"
            pin = remote.get("pin") or ""
            line = auth.token_config_line(url, token, pin or None)
            audit.append(state_db, op="token:create", principal=args.name, arg=args.name)
            return {
                "ok": True,
                "token": token,
                "name": args.name,
                "scopes": (args.scopes or "search,read").split(","),
                "config_line": line,
                "note": "token 只显示这一次；请立即保存",
            }
        if args.op == "list":
            return {"tokens": auth.list_tokens(conn)}
        if args.op == "revoke":
            if not args.name:
                raise FobError("bad_request", "token revoke 需要 <名称>")
            ok = auth.revoke_token(conn, args.name)
            return {"ok": ok, "name": args.name}
    finally:
        conn.close()
    raise FobError("bad_request", f"未知 token 操作：{args.op}")


def _setup_token(sub) -> None:
    p = sub.add_parser("token", help="设备 token 管理（服务器本机）")
    sp = p.add_subparsers(dest="op", required=True)
    pc = sp.add_parser("create", help="创建 token（只显示一次）")
    pc.add_argument("--name", required=False, help="设备名，如 公司电脑")
    pc.add_argument("--scopes", default="search,read", help="逗号分隔：search,read,write,index")
    pc.add_argument("--ttl", default="90d", help="90d / never / 30d")
    pc.add_argument("--url", help="可覆盖粘贴行中的远端 URL")
    pc.set_defaults(handler=_cmd_token)
    sp.add_parser("list", help="列出 token（不含完整 token）").set_defaults(handler=_cmd_token)
    pr = sp.add_parser("revoke", help="撤销 token（即时生效）")
    pr.add_argument("name")
    pr.set_defaults(handler=_cmd_token)


def _cmd_session(args) -> dict:
    from . import auth

    conn = _auth_conn()
    try:
        if args.op == "list":
            return {"sessions": auth.list_sessions(conn)}
        if args.op == "revoke":
            n = auth.revoke_session(conn, args.target)
            return {"ok": n > 0, "revoked": n, "target": args.target}
    finally:
        conn.close()
    raise FobError("bad_request", f"未知 session 操作：{args.op}")


def _setup_session(sub) -> None:
    p = sub.add_parser("session", help="浏览器会话管理（服务器本机）")
    sp = p.add_subparsers(dest="op", required=True)
    sp.add_parser("list", help="列出会话（sid 仅前缀）").set_defaults(handler=_cmd_session)
    pr = sp.add_parser("revoke", help="撤销会话：<sid前缀> 或 all")
    pr.add_argument("target")
    pr.set_defaults(handler=_cmd_session)


def _cmd_audit(args) -> dict:
    from . import audit as audit_mod, auth

    state_db = auth.default_state_db()
    records = audit_mod.read(state_db, tail=args.tail, op=args.op)
    return {"records": records, "path": str(audit_mod.audit_dir(state_db))}


def _setup_passwd(sub) -> None:
    p = sub.add_parser("passwd", help="设置网页登录用户（用户名+密码，服务器本机；只存哈希）")
    p.add_argument("username", help="用户名")
    p.add_argument("--stdin", action="store_true", help="从标准输入读一行密码（脚本用）；缺省交互式输入两次")
    p.set_defaults(handler=_cmd_passwd)


def _cmd_passwd(args) -> dict:
    import getpass

    from . import auth

    if args.stdin:
        pw = sys.stdin.readline().rstrip("\r\n")
    else:
        pw = getpass.getpass("新密码: ")
        if pw != getpass.getpass("再输一次: "):
            raise FobError("invalid", "两次输入不一致")
    if not pw:
        raise FobError("invalid", "密码不能为空")
    return auth.set_password(args.username, pw)


def _setup_audit(sub) -> None:
    p = sub.add_parser("audit", help="读取审计日志（JSONL）")
    p.add_argument("--tail", type=int, default=50)
    p.add_argument("--op", help="按 op 过滤")
    p.set_defaults(handler=_cmd_audit)


# ── serve（API 服务） ───────────────────────────────────────────────
def _cmd_serve(args) -> dict:
    from . import paths as _paths
    from .serve.api import serve

    cfg = config.load_machine()
    root = paths.find_local_root(cfg)
    if root is None:
        vp = (cfg.get("vault") or {}).get("path")
        root = Path(vp).expanduser() if vp else None
    serve(root, host=args.host, port=args.port)
    return {"ok": True}  # 不可达（serve 阻塞）


def _setup_serve(sub) -> None:
    p = sub.add_parser("serve", help="启动查询 API（默认 127.0.0.1:27124，盘离线也照常启动）")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.set_defaults(handler=_cmd_serve)


# ── snapshot ────────────────────────────────────────────────────────
def _cmd_snapshot(args) -> dict:
    from .snapshot import take_snapshot

    return take_snapshot()


def _setup_snapshot(sub) -> None:
    sub.add_parser("snapshot", help="立即执行一次快照（rsync 到 backup.dir，保留 keep_days）").set_defaults(
        handler=_cmd_snapshot
    )


# ── 组装 ────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fob",
        description="fenix-obsidian 查询层：本地直查 USB 资料盘，或经 HTTPS 远程查询。默认输出 JSON。",
    )
    parser.add_argument("--version", action="version", version=f"fob {__version__}")
    parser.add_argument("--text", action="store_true", help="输出人类可读形态而非 JSON")
    parser.add_argument("--local", action="store_true", help="强制本地模式")
    parser.add_argument("--remote", action="store_true", help="强制远端模式")
    sub = parser.add_subparsers(dest="command")
    for name, entry in COMMANDS.items():
        entry["setup"](sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        err = FobError("no_command", "缺少子命令", "运行 fob --help 查看命令面", exit_code=EXIT_UNAVAILABLE)
        emit_json(err.payload())
        return err.exit_code
    try:
        payload = handler(args)
        if getattr(args, "text", False):
            emit_text(payload)
        else:
            emit_json(payload)
        return 0
    except FobError as e:
        emit_json(e.payload())
        return e.exit_code
    except KeyboardInterrupt:
        return 130


COMMANDS["status"] = {"setup": _setup_status, "handler": _cmd_status, "help": "报告盘 / 待增量 / 远端 / embeddings / 服务端口（doctor 为别名）"}
COMMANDS["init"] = {"setup": _setup_init, "handler": _cmd_init, "help": "初始化盘或服务器"}
COMMANDS["config"] = {"setup": _setup_config, "handler": _cmd_config, "help": "配置读写"}
COMMANDS["index"] = {"setup": _setup_index, "handler": _cmd_index, "help": "增量 / 全量索引"}
COMMANDS["search"] = {"setup": _setup_search, "handler": _cmd_search, "help": "混合检索"}
COMMANDS["read"] = {"setup": _setup_read, "handler": _cmd_read, "help": "按定位读取原文"}
COMMANDS["render"] = {"setup": _setup_render, "handler": _cmd_render, "help": "PDF/PPTX 页渲染为 PNG"}
COMMANDS["list"] = {"setup": _setup_list, "handler": _cmd_list, "help": "列出已索引文件"}
COMMANDS["tags"] = {"setup": _setup_tags, "handler": _cmd_tags, "help": "标签统计"}
COMMANDS["links"] = {"setup": _setup_links, "handler": _cmd_links, "help": "wikilink 出链"}
COMMANDS["backlinks"] = {"setup": _setup_backlinks, "handler": _cmd_backlinks, "help": "wikilink 反链"}
COMMANDS["open"] = {"setup": _setup_open, "handler": _cmd_open, "help": "查看器深链"}
COMMANDS["add"] = {"setup": _setup_add, "handler": _cmd_add, "help": "拷入 vault 或写笔记"}
COMMANDS["token"] = {"setup": _setup_token, "handler": _cmd_token, "help": "设备 token 管理"}
COMMANDS["session"] = {"setup": _setup_session, "handler": _cmd_session, "help": "浏览器会话管理"}
COMMANDS["passwd"] = {"setup": _setup_passwd, "handler": _cmd_passwd, "help": "设置网页登录用户"}
COMMANDS["audit"] = {"setup": _setup_audit, "handler": _cmd_audit, "help": "审计日志读取"}
COMMANDS["serve"] = {"setup": _setup_serve, "handler": _cmd_serve, "help": "启动查询 API"}
COMMANDS["snapshot"] = {"setup": _setup_snapshot, "handler": _cmd_snapshot, "help": "立即快照"}


if __name__ == "__main__":
    sys.exit(main())
