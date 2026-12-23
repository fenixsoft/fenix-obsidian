"""SQLite 索引存储：<盘>/fenix-obsidian/index/fob.sqlite。

表：docs / passages / links / meta / fts_lex（jieba 预分词 BM25）/ fts_tri（trigram）/ vecs（向量）。
所有路径一律为 vault 相对路径（`/` 分隔），MUST NOT 存绝对路径（索引随盘可移植）。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS docs(
    doc_id      INTEGER PRIMARY KEY,
    relpath     TEXT NOT NULL UNIQUE,
    ext         TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    mtime       REAL NOT NULL DEFAULT 0,
    size        INTEGER NOT NULL DEFAULT 0,
    sha256      TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'ok',
    props       TEXT NOT NULL DEFAULT '{}',
    n_passages  INTEGER NOT NULL DEFAULT 0,
    indexed_at  TEXT NOT NULL DEFAULT '',
    error       TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS passages(
    pid          INTEGER PRIMARY KEY,
    doc_id       INTEGER NOT NULL REFERENCES docs(doc_id) ON DELETE CASCADE,
    ord          INTEGER NOT NULL,
    locator      TEXT NOT NULL DEFAULT '{}',
    heading_path TEXT NOT NULL DEFAULT '[]',
    text         TEXT NOT NULL DEFAULT '',
    ntokens      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_passages_doc ON passages(doc_id, ord);

CREATE TABLE IF NOT EXISTS links(
    src_relpath  TEXT NOT NULL,
    target       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_links_src ON links(src_relpath);
CREATE INDEX IF NOT EXISTS idx_links_target ON links(target);

CREATE TABLE IF NOT EXISTS meta(
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts_lex USING fts5(
    title_tokens, heading_tokens, body_tokens, pid UNINDEXED
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts_tri USING fts5(
    title, body, pid UNINDEXED, tokenize='trigram'
);

CREATE TABLE IF NOT EXISTS vecs(
    pid   INTEGER PRIMARY KEY,
    model TEXT NOT NULL DEFAULT '',
    blob  BLOB NOT NULL
);
"""

FTS_TABLES = ("fts_lex", "fts_tri", "vecs")
REQUIRED_TABLES = (
    "docs",
    "passages",
    "links",
    "meta",
    "fts_lex",
    "fts_tri",
    "vecs",
)


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def create_db(db_path: Path) -> sqlite3.Connection:
    """创建（或补齐）库 schema；已存在的表不受影响。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def drop_all(conn: sqlite3.Connection) -> None:
    """全量重建用：删除所有表与索引（含 FTS 虚拟表）。"""
    for name in FTS_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {name}")
    for name in (
        "idx_passages_doc",
        "idx_links_src",
        "idx_links_target",
    ):
        conn.execute(f"DROP INDEX IF EXISTS {name}")
    for name in ("passages", "links", "docs", "meta"):
        conn.execute(f"DROP TABLE IF EXISTS {name}")
    conn.commit()


def rebuild(conn: sqlite3.Connection) -> None:
    drop_all(conn)
    conn.executescript(SCHEMA)
    conn.commit()


def get_meta(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def upsert_doc(
    conn: sqlite3.Connection,
    relpath: str,
    ext: str,
    title: str,
    mtime: float,
    size: int,
    sha256: str,
    status: str,
    props: dict,
    error: str = "",
    indexed_at: str = "",
) -> int:
    """插入或更新文档行，返回 doc_id。清空该文档旧段落 / 链接由调用方配合 replace_passages 完成。"""
    cur = conn.execute(
        "INSERT INTO docs(relpath, ext, title, mtime, size, sha256, status, props, "
        "n_passages, indexed_at, error) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(relpath) DO UPDATE SET "
        "ext=excluded.ext, title=excluded.title, mtime=excluded.mtime, "
        "size=excluded.size, sha256=excluded.sha256, status=excluded.status, "
        "props=excluded.props, n_passages=excluded.n_passages, "
        "indexed_at=excluded.indexed_at, error=excluded.error",
        (
            relpath,
            ext,
            title,
            mtime,
            size,
            sha256,
            status,
            json.dumps(props, ensure_ascii=False, default=str),
            0,
            indexed_at,
            error,
        ),
    )
    row = conn.execute("SELECT doc_id FROM docs WHERE relpath=?", (relpath,)).fetchone()
    return int(row["doc_id"])


def clear_doc_rows(conn: sqlite3.Connection, doc_id: int) -> None:
    """删除文档的旧段落与其 FTS / 向量行（links 按 relpath 清理）。"""
    old = conn.execute("SELECT pid FROM passages WHERE doc_id=?", (doc_id,)).fetchall()
    for r in old:
        conn.execute("DELETE FROM fts_lex WHERE pid=?", (r["pid"],))
        conn.execute("DELETE FROM fts_tri WHERE pid=?", (r["pid"],))
        conn.execute("DELETE FROM vecs WHERE pid=?", (r["pid"],))
    conn.execute("DELETE FROM passages WHERE doc_id=?", (doc_id,))


def add_passage(
    conn: sqlite3.Connection,
    doc_id: int,
    ord: int,
    locator: dict,
    heading_path: list[str],
    text: str,
    ntokens: int,
) -> int:
    cur = conn.execute(
        "INSERT INTO passages(doc_id, ord, locator, heading_path, text, ntokens) "
        "VALUES(?,?,?,?,?,?)",
        (doc_id, ord, json.dumps(locator, ensure_ascii=False), json.dumps(heading_path, ensure_ascii=False), text, ntokens),
    )
    return int(cur.lastrowid)


def add_link(conn: sqlite3.Connection, src_relpath: str, target: str) -> None:
    conn.execute("INSERT INTO links(src_relpath, target) VALUES(?,?)", (src_relpath, target))


def add_vec(conn: sqlite3.Connection, pid: int, model: str, blob: bytes) -> None:
    conn.execute(
        "INSERT INTO vecs(pid, model, blob) VALUES(?,?,?) "
        "ON CONFLICT(pid) DO UPDATE SET model=excluded.model, blob=excluded.blob",
        (pid, model, blob),
    )


def delete_doc(conn: sqlite3.Connection, relpath: str) -> None:
    row = conn.execute("SELECT doc_id FROM docs WHERE relpath=?", (relpath,)).fetchone()
    if row:
        clear_doc_rows(conn, int(row["doc_id"]))
    conn.execute("DELETE FROM docs WHERE relpath=?", (relpath,))
    conn.execute("DELETE FROM links WHERE src_relpath=?", (relpath,))


def count_docs(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) c FROM docs").fetchone()["c"])


def count_passages(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) c FROM passages").fetchone()["c"])
