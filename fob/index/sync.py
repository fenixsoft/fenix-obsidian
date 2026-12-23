"""增量同步：扫描 vault 与索引比对，mtime+size 变化 → 重算 sha256 → 内容变了才重抽取。

本模块先提供扫描 / 统计原语；整盘增量落库的 `sync_disk` 在索引管线中实现。
扫描跳过清单：.obsidian/、.trash/、以 . 开头的文件与目录、index/、viewer/。
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path

SKIP_DIRS = {".obsidian", ".trash", "index", "viewer"}


def relpath_of(p: Path, vault_dir: Path) -> str:
    """vault 相对路径，统一 `/` 分隔。"""
    return p.relative_to(vault_dir).as_posix()


def is_skipped(relpath: str) -> bool:
    parts = relpath.split("/")
    return any(part.startswith(".") or part in SKIP_DIRS for part in parts[:-1]) or (
        Path(relpath).name.startswith(".")
    )


def iter_vault_files(vault_dir: Path):
    """遍历 vault 下的可索引文件（已按跳过清单过滤），产出 (relpath, Path)。"""
    if not vault_dir.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(vault_dir):
        # 原地过滤目录：跳过点目录与清单目录
        dirnames[:] = [
            d for d in sorted(dirnames)
            if not d.startswith(".") and d not in SKIP_DIRS
        ]
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            p = Path(dirpath) / fn
            yield relpath_of(p, vault_dir), p


def file_state(p: Path) -> tuple[float, int]:
    st = p.stat()
    return st.st_mtime, st.st_size


def scan_changes(vault_dir: Path, conn: sqlite3.Connection) -> tuple[list[str], list[str]]:
    """对比索引与磁盘。返回 (changed_relpaths, deleted_relpaths)。

    changed = 新文件 + mtime/size 与索引不同的文件（内容是否真变由 sha256 二次确认）。
    """
    known: dict[str, tuple[float, int]] = {}
    for row in conn.execute("SELECT relpath, mtime, size FROM docs"):
        known[row["relpath"]] = (row["mtime"], row["size"])
    on_disk: set[str] = set()
    changed: list[str] = []
    for rel, p in iter_vault_files(vault_dir):
        on_disk.add(rel)
        mtime, size = file_state(p)
        if rel not in known or known[rel] != (mtime, size):
            changed.append(rel)
    deleted = sorted(set(known) - on_disk)
    return changed, deleted


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_pending(vault_dir: Path, conn: sqlite3.Connection) -> int:
    changed, deleted = scan_changes(vault_dir, conn)
    return len(changed) + len(deleted)


# ── 增量落库 ────────────────────────────────────────────────────────
def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sync_disk(
    root: Path,
    conn: sqlite3.Connection,
    embedder=None,
    rebuild: bool = False,
    chunk_chars: int = 500,
    overlap: int = 50,
) -> dict:
    """对整个盘做一次增量同步。

    mtime+size 变化 → 重算 sha256 → 内容真变才重抽取；未变化文件 indexed_at 不变；
    删除文件从 docs / passages / links / fts_lex / fts_tri / vecs 全部移除。
    """
    from datetime import datetime, timezone

    from .. import config, paths
    from ..extract import chunk_passages, extract_document
    from . import store, tokenize

    dcfg = config.load_disk(root)
    marker = paths.read_marker(root)
    vault_name = marker.get("vault") or dcfg.get("vault") or ""
    vault_dir = root / "vaults" / vault_name

    if rebuild:
        store.rebuild(conn)

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    changed, deleted = scan_changes(vault_dir, conn)

    stats = {
        "vault": vault_name,
        "root": str(root),
        "extracted": 0,
        "content_unchanged": 0,
        "deleted": 0,
        "docs": 0,
        "passages": 0,
        "errors": 0,
    }

    vec_jobs: list[tuple[int, str]] = []  # (pid, text) 批量编码

    for rel in changed:
        file = vault_dir / rel
        if not file.is_file():
            continue
        sha = sha256_of(file)
        row = conn.execute("SELECT sha256 FROM docs WHERE relpath=?", (rel,)).fetchone()
        if row and row["sha256"] == sha:
            # mtime/size 变了但内容没变：只刷新 mtime/size，不重抽取
            mtime, size = file_state(file)
            conn.execute(
                "UPDATE docs SET mtime=?, size=? WHERE relpath=?", (mtime, size, rel)
            )
            stats["content_unchanged"] += 1
            continue

        mtime, size = file_state(file)
        ext = file.suffix.lower().lstrip(".")
        res = extract_document(file)
        if res.status != "ok":
            stats["errors"] += 1
        # 段落切块：超长段落按 chunk_chars/overlap 切分并标注 chunk: "k/n"
        # （specs/content-extraction「段落切块」MUST；不足 max_chars 原样保留）
        passages = chunk_passages(res.passages, max_chars=chunk_chars, overlap=overlap)
        # 清掉旧行（若为更新）
        store.delete_doc(conn, rel)
        doc_id = store.upsert_doc(
            conn,
            relpath=rel,
            ext=ext,
            title=res.title or file.stem,
            mtime=mtime,
            size=size,
            sha256=sha,
            status=res.status,
            props=res.props,
            error=res.error,
            indexed_at=now,
        )
        title_tokens = tokenize.tokenize(res.title or file.stem)
        for ord_, ps in enumerate(passages):
            text = ps.text or ""
            ntok = len(tokenize.tokenize(text).split(" ")) if text else 0
            pid = store.add_passage(
                conn,
                doc_id=doc_id,
                ord=ord_,
                locator=ps.locator,
                heading_path=ps.heading_path,
                text=text,
                ntokens=ntok,
            )
            heading_tokens = tokenize.tokenize(" ".join(ps.heading_path))
            conn.execute(
                "INSERT INTO fts_lex(title_tokens, heading_tokens, body_tokens, pid) VALUES(?,?,?,?)",
                (title_tokens, heading_tokens, tokenize.tokenize(text), pid),
            )
            conn.execute(
                "INSERT INTO fts_tri(title, body, pid) VALUES(?,?,?)",
                (res.title or file.stem, text, pid),
            )
            if embedder is not None:
                # 空文本段落（needs_ocr 占位等）也要有向量行，保证 vecs 与 passages 一一对应
                vec_jobs.append((pid, text))
        for link in res.links:
            store.add_link(conn, rel, link["target"])
        conn.execute(
            "UPDATE docs SET n_passages=? WHERE doc_id=?",
            (len(passages), doc_id),
        )
        stats["extracted"] += 1

    for rel in deleted:
        store.delete_doc(conn, rel)
        stats["deleted"] += 1

    # 向量批编码
    if vec_jobs and embedder is not None:
        import numpy as np

        pids = [p for p, _ in vec_jobs]
        texts = [t for _, t in vec_jobs]
        matrix = np.asarray(embedder.encode(texts), dtype="float32")
        for pid, row_vec in zip(pids, matrix):
            store.add_vec(conn, pid, embedder.name, row_vec.astype("float32").tobytes())

    store.set_meta(conn, "embeddings", embedder.name if embedder is not None else "disabled")
    store.set_meta(conn, "schema", "1")
    store.set_meta(conn, "last_sync", _now_iso())
    conn.commit()

    stats["docs"] = store.count_docs(conn)
    stats["passages"] = store.count_passages(conn)
    stats["embeddings"] = embedder.name if embedder is not None else "disabled"
    return stats


def ensure_embedder(root: Path, conn: sqlite3.Connection | None = None):
    """按盘级配置与 env 决定本次同步是否启用向量（真实模型不可用 → None 并记 disabled）。"""
    from .. import config
    from . import embeddings

    dcfg = config.load_disk(root)
    emb, meta_val = embeddings.cached_probe(root, dcfg)
    if conn is not None:
        from . import store

        store.set_meta(conn, "embeddings", meta_val)
        conn.commit()
    return emb


def ensure_ready(root: Path, conn: sqlite3.Connection, threshold: int = 200) -> tuple[bool, int]:
    """本地 search 前的有界增量同步：≤ threshold 个变化就地同步并返回 (True, n)，
    超过阈值返回 (False, n) 由调用方报 needs_index。"""
    from .. import config, paths

    dcfg = config.load_disk(root)
    vault_name = paths.read_marker(root).get("vault") or dcfg.get("vault") or ""
    vault_dir = root / "vaults" / vault_name
    changed, deleted = scan_changes(vault_dir, conn)
    n = len(changed) + len(deleted)
    if n == 0:
        return True, 0
    if n > threshold:
        return False, n
    embedder = ensure_embedder(root, conn)
    sync_disk(root, conn, embedder=embedder)
    return True, n

