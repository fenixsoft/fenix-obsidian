"""按定位读取原文与衍生命令：read / render / list / tags / links / backlinks / open / add。

read 不依赖索引（原文件即时抽取）；--passage K 依赖索引。
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .config import load_server
from .errors import FobError, invalid_path, needs_index
from .extract import extract_document
from .index import store
from .search.pipeline import doc_has_tag

INLINE_TAG_RE = re.compile(r"(?:^|\s)#([^\s#《》»«]{1,48})")


# ── 路径安全 ────────────────────────────────────────────────────────
def safe_resolve(vault_dir: Path, relpath: str) -> Path:
    """resolve() 后必须仍在 vault 内；防兄弟目录前缀绕过（不得用裸 startswith）。"""
    root = vault_dir.resolve()
    p = (root / relpath).resolve()
    if p != root and root not in p.parents:
        raise invalid_path(relpath)
    return p


# ── 查看器深链 ──────────────────────────────────────────────────────
def load_registry(root: Path) -> list[dict]:
    """读取 viewer/registry.json（markport 维护的 vault id 注册表）。兼容多种形态。"""
    reg = root / "viewer" / "registry.json"
    if not reg.is_file():
        return []
    try:
        data = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if isinstance(data, dict):
        vaults = data.get("vaults")
        if isinstance(vaults, list):
            return [v for v in vaults if isinstance(v, dict)]
        # {id: path} 映射形态，以及 markport VaultRegistry.save 实际落盘的
        # {id: {path, ts, open}} 形态（值为 dict）
        out = []
        for k, v in data.items():
            if k == "vaults":
                continue
            if isinstance(v, str):
                out.append({"id": k, "path": v})
            elif isinstance(v, dict):
                out.append({"id": k, **v})
        return out
    if isinstance(data, list):
        return [v for v in data if isinstance(v, dict)]
    return []


def find_vault_id(root: Path, vault_name: str) -> str | None:
    vault_dir_name = f"vaults/{vault_name}"
    for v in load_registry(root):
        path = str(v.get("path") or v.get("vaultPath") or "")
        name = str(v.get("name") or v.get("vault") or "")
        if path.rstrip("/").endswith(vault_dir_name) or (vault_name and name == vault_name):
            return str(v.get("id") or v.get("vaultId") or "")
    return None


def open_url(root: Path, relpath: str, mode: str = "local") -> str:
    """本地 http://127.0.0.1:27125/vault/<id>/<relpath>；远端 <public_url>/vault/<id>/<relpath>。"""
    scfg = load_server()
    from . import paths as _paths

    vault_name = _paths.read_marker(root).get("vault") or ""
    vault_id = find_vault_id(root, vault_name) or vault_name
    if mode == "remote":
        base = (scfg.get("public_url") or "").rstrip("/")
        if not base:
            return ""
        return f"{base}/vault/{vault_id}/{relpath}"
    port = (scfg.get("viewer") or {}).get("port", 27125)
    return f"http://127.0.0.1:{port}/vault/{vault_id}/{relpath}"


def make_open_url_fn(root: Path, mode: str):
    def fn(relpath: str, locator: dict) -> str:
        return open_url(root, relpath, mode)

    return fn


# ── read ────────────────────────────────────────────────────────────
def read_content(
    vault_dir: Path,
    relpath: str,
    page: int | None = None,
    slide: int | None = None,
    section: str | None = None,
    passage_no: int | None = None,
    lines: tuple[int, int] | None = None,
    max_chars: int | None = None,
    conn=None,
) -> dict:
    file = safe_resolve(vault_dir, relpath)
    if not file.is_file():
        raise FobError("not_found", f"文件不存在：{relpath}", "先 fob list 确认相对路径")
    ext = file.suffix.lower().lstrip(".")

    passages: list = []
    res = extract_document(file)
    if res.status not in ("ok", "needs_libreoffice"):
        passages = []
    else:
        passages = res.passages

    locator: dict = {}
    next_locator: dict | None = None
    truncated = False

    if page is not None:
        chosen = [p for p in passages if p.locator.get("page") == page]
        locator = {"page": page}
        text = "\n".join(p.text for p in chosen).strip()
        flags = sorted({f for p in chosen for f in p.flags})
        if not text and "needs_ocr" in flags:
            raise FobError("needs_ocr", f"第 {page} 页无文本层", "可执行 fob render 生成图片后交给多模态模型")
    elif slide is not None:
        chosen = [p for p in passages if p.locator.get("slide") == slide]
        locator = {"slide": slide}
        text = "\n".join(p.text for p in chosen).strip()
    elif section is not None:
        chosen = [p for p in passages if section in p.heading_path]
        locator = {"section": section}
        text = "\n\n".join(p.text for p in chosen if p.text).strip()
    elif lines is not None:
        locator = {"lines": f"{lines[0]}-{lines[1]}"}
        raw = file.read_text(encoding="utf-8", errors="replace").splitlines()
        a = max(1, lines[0])
        b = min(len(raw), lines[1])
        text = "\n".join(raw[a - 1 : b])
    elif passage_no is not None:
        if conn is None:
            raise needs_index(0)
        row = conn.execute(
            "SELECT p.pid, p.ord, p.locator, p.text FROM passages p "
            "JOIN docs d ON d.doc_id=p.doc_id WHERE d.relpath=? AND p.ord=?",
            (relpath, passage_no - 1),
        ).fetchone()
        if row is None:
            raise FobError("not_found", f"索引中无第 {passage_no} 段：{relpath}", "先执行 fob index")
        locator = json.loads(row["locator"] or "{}")
        locator["passage"] = passage_no
        text = row["text"] or ""
    else:
        locator = {"all": True}
        text = "\n\n".join(p.text for p in passages if p.text).strip()
        if not passages:
            text = file.read_text(encoding="utf-8", errors="replace")

    if max_chars is not None and len(text) > max_chars:
        truncated = True
        # next_locator：截断边界所在段落的定位
        acc = 0
        for p in passages:
            end = acc + len(p.text)
            if end > max_chars:
                next_locator = dict(p.locator)
                break
            acc = end + 2
        if next_locator is None:
            next_locator = {"offset": max_chars}
        text = text[:max_chars]

    return {
        "relpath": relpath,
        "ext": ext,
        "title": res.title or file.stem,
        "locator": locator,
        "text": text,
        "truncated": truncated,
        "next_locator": next_locator,
    }


# ── render ──────────────────────────────────────────────────────────
def render_page(
    vault_dir: Path,
    relpath: str,
    page: int | None,
    out_path: Path,
    slide: int | None = None,
    dpi: int = 150,
) -> dict:
    import tempfile

    file = safe_resolve(vault_dir, relpath)
    if not file.is_file():
        raise FobError("not_found", f"文件不存在：{relpath}")
    target = file
    tmp = None
    if slide is not None:
        from .extract.legacy import soffice_available

        if not soffice_available():
            raise FobError("needs_libreoffice", "PPTX 渲染需要 LibreOffice", "安装 soffice 后重试")
        from .extract.legacy import convert_to_ooxml

        tmp = tempfile.TemporaryDirectory(prefix="fob-render-")
        converted = convert_to_ooxml(file, ".pdf", Path(tmp.name))
        if converted is None:
            tmp.cleanup()
            raise FobError("render_failed", f"LibreOffice 转 PDF 失败：{relpath}")
        target = converted
        page_no = slide
    else:
        if page is None:
            raise FobError("bad_request", "render 需要 --page N 或 --slide N")
        page_no = page

    import fitz

    doc = fitz.open(str(target))
    try:
        if not (1 <= page_no <= doc.page_count):
            raise FobError("bad_request", f"页码超出范围：{page_no}（共 {doc.page_count} 页）")
        p = doc[page_no - 1]
        pix = p.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(out_path))
        width, height = pix.width, pix.height
    finally:
        doc.close()
        if tmp is not None:
            tmp.cleanup()
    return {"ok": True, "out": str(out_path), "page": page_no, "width": width, "height": height}


# ── list / tags / links ─────────────────────────────────────────────
def list_docs(conn, ext: str | None = None, path: str | None = None, tag: str | None = None,
              limit: int = 100, sort: str = "mtime") -> dict:
    q = "SELECT relpath, ext, title, mtime, size, status, props FROM docs"
    order = " ORDER BY mtime DESC, relpath" if sort == "mtime" else " ORDER BY title COLLATE NOCASE, relpath"
    rows = conn.execute(q + order).fetchall()
    ext_filter = {e.strip().lstrip(".").lower() for e in ext.split(",")} if ext else None
    files = []
    for r in rows:
        relpath = r["relpath"]
        if ext_filter and r["ext"].lower() not in ext_filter:
            continue
        if path and not relpath.startswith(path):
            continue
        props = json.loads(r["props"] or "{}")
        if tag:
            texts = "\n".join(
                row["text"] or ""
                for row in conn.execute(
                    "SELECT text FROM passages WHERE doc_id IN (SELECT doc_id FROM docs WHERE relpath=?)",
                    (relpath,),
                )
            )
            if not doc_has_tag(props, texts, tag, r["ext"]):
                continue
        files.append({
            "relpath": relpath,
            "ext": r["ext"],
            "title": r["title"],
            "mtime": r["mtime"],
            "size": r["size"],
            "status": r["status"],
        })
        if len(files) >= limit:
            break
    return {"files": files, "total": len(files)}


def collect_tags(conn) -> dict:
    counts: dict[str, int] = {}
    for r in conn.execute("SELECT ext, props FROM docs"):
        props = json.loads(r["props"] or "{}")
        tags = props.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        for t in tags:
            counts[t] = counts.get(t, 0) + 1
    # 正文内联 #标签（仅 md）
    for r in conn.execute(
        "SELECT d.ext, p.text FROM passages p JOIN docs d ON d.doc_id=p.doc_id WHERE d.ext='md'"
    ):
        for m in INLINE_TAG_RE.finditer(r["text"] or ""):
            t = m.group(1).rstrip(".,，。;；:：")
            if t:
                counts[t] = counts.get(t, 0) + 1
    tags = [{"tag": k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {"tags": tags}


def _target_matches(target: str, relpath: str) -> bool:
    t = target.strip()
    if t == relpath:
        return True
    stem = Path(relpath).stem
    return t == stem or Path(t).stem == stem


def resolve_target(conn, target: str) -> str | None:
    """wikilink 目标解析到真实 relpath：精确 → +.md → 同名 stem（Obsidian shortest 链接语义）。"""
    rows = [r["relpath"] for r in conn.execute("SELECT relpath FROM docs")]
    if target in rows:
        return target
    if f"{target}.md" in rows:
        return f"{target}.md"
    stem = Path(target).stem or target
    md_matches = sorted(r for r in rows if r.endswith(".md") and Path(r).stem == stem)
    if md_matches:
        return md_matches[0]
    name_matches = sorted(r for r in rows if r.endswith(f"/{target}.md"))
    if name_matches:
        return name_matches[0]
    return None


def links_of(conn, relpath: str) -> dict:
    rows = conn.execute("SELECT target FROM links WHERE src_relpath=?", (relpath,)).fetchall()
    out = []
    for r in rows:
        target = r["target"]
        out.append({"target": target, "resolved": resolve_target(conn, target)})
    return {"relpath": relpath, "links": out}


def backlinks_of(conn, relpath: str) -> dict:
    rows = conn.execute("SELECT DISTINCT src_relpath, target FROM links").fetchall()
    out = sorted({r["src_relpath"] for r in rows if _target_matches(r["target"], relpath)})
    return {"relpath": relpath, "backlinks": out}


# ── add ─────────────────────────────────────────────────────────────
def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def add_to_vault(
    root: Path,
    conn,
    source: Path | None,
    to: str = "00-Inbox",
    title: str | None = None,
    text: str | None = None,
    sync_fn=None,
) -> dict:
    """本地模式：拷入 vault（按 sha256 去重）或写一条 md 笔记，并触发增量同步。"""
    from . import paths as _paths

    vault_name = _paths.read_marker(root).get("vault") or ""
    vault_dir = root / "vaults" / vault_name
    dest_dir = safe_resolve(vault_dir, to)
    dest_dir.mkdir(parents=True, exist_ok=True)

    added: list[str] = []
    duplicates: list[str] = []

    if text is not None:
        name = title or f"note-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
        fname = re.sub(r'[\\/:*?"<>|]+', "-", name).strip() or "note"
        target = dest_dir / f"{fname}.md"
        n = 1
        while target.exists():
            n += 1
            target = dest_dir / f"{fname}-{n}.md"
        frontmatter = f"---\ntitle: {name}\nadded: {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n---\n\n"
        target.write_text(frontmatter + text + ("\n" if not text.endswith("\n") else ""), encoding="utf-8")
        added.append(target.relative_to(vault_dir).as_posix())
    elif source is not None:
        src = Path(source).expanduser()
        if src.is_dir():
            files = sorted(p for p in src.rglob("*") if p.is_file() and not p.name.startswith("."))
        elif src.is_file():
            files = [src]
        else:
            raise FobError("not_found", f"源不存在：{src}")
        for f in files:
            sha = _sha256(f)
            row = conn.execute("SELECT relpath FROM docs WHERE sha256=?", (sha,)).fetchone()
            if row:
                duplicates.append(row["relpath"])
                continue
            target = dest_dir / f.name
            n = 1
            while target.exists():
                # 同名不同内容：加序号
                if _sha256(target) == sha:
                    duplicates.append(target.relative_to(vault_dir).as_posix())
                    break
                n += 1
                target = dest_dir / f"{f.stem}-{n}{f.suffix}"
            else:
                shutil.copy2(f, target)
                added.append(target.relative_to(vault_dir).as_posix())
    else:
        raise FobError("bad_request", "add 需要文件 / 目录参数，或 --text 直接写笔记")

    stats = None
    if added and sync_fn is not None:
        stats = sync_fn()
    return {"ok": True, "added": added, "duplicates": duplicates, "stats": stats}
