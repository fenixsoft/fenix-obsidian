"""索引存储与增量同步：建库、可移植、增量、删除清理、跳过清单、--rebuild、向量、watcher。"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from fob.index import store, sync, tokenize
from fob.index.embeddings import FakeEmbedder
from tests.cli_runner import REPO_ROOT


def _make_disk(tmp_path: Path, files: dict[str, str] | None = None) -> Path:
    from fob.init import init_disk

    mount = tmp_path / "usb"
    mount.mkdir()
    info = init_disk(mount, "fenix")
    root = Path(info["root"])
    vault = root / "vaults" / "fenix"
    for rel, content in (files or {}).items():
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


def _sync(root: Path, rebuild: bool = False, embedder=None) -> dict:
    conn = store.connect(root / "index" / "fob.sqlite")
    try:
        return sync.sync_disk(root, conn, embedder=embedder, rebuild=rebuild)
    finally:
        conn.close()


def _files(root: Path) -> dict[str, str]:
    return {
        "10-Notes/网络.md": "---\ntitle: 家庭网络\ntags:\n  - 服务器\n---\n\n# 家庭网络\n\n## 设备\n\n管理员账号在 NAS 笔记里。\n",
        "10-Notes/NAS.md": "# NAS\n\n管理地址 192.168.1.10，型号 RTX4090。\n",
        "40-References/guide.html": "<html><head><title>指南</title></head><body><h1>指南</h1><p>单体部署即可。</p></body></html>",
    }


# ── 建库与可移植 ────────────────────────────────────────────────────
def test_create_db_all_tables(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    conn.close()
    for t in ("docs", "passages", "links", "meta", "fts_lex", "fts_tri", "vecs"):
        assert t in names


def test_docs_only_relative_paths(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    rows = conn.execute("SELECT relpath FROM docs").fetchall()
    passages = conn.execute("SELECT pid FROM passages LIMIT 1").fetchall()
    conn.close()
    rels = {r for (r,) in rows}
    # fixtures 3 个 + 模板 Home.md + 5 个 .base（.base 未注册 → status unsupported）
    assert {"10-Notes/网络.md", "10-Notes/NAS.md", "40-References/guide.html"} <= rels
    assert len(rows) == 9
    assert passages
    for (rel,) in rows:
        assert not rel.startswith("/"), f"索引不得存绝对路径：{rel}"
        assert "\\" not in rel


def test_index_portable_after_move(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    moved = tmp_path / "elsewhere"
    shutil.copytree(root.parent, moved)
    new_root = moved / "fenix-obsidian"
    conn = store.connect(new_root / "index" / "fob.sqlite")
    try:
        rows = conn.execute(
            "SELECT p.pid FROM passages p JOIN fts_lex f ON f.pid = p.pid WHERE fts_lex MATCH ?",
            ('"nas"',),
        ).fetchall()
    finally:
        conn.close()
    assert rows, "移动盘目录后无需重建即可命中（相对路径）"


# ── 增量 ────────────────────────────────────────────────────────────
def test_single_file_change_reindexes_only_that_doc(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    conn = store.connect(root / "index" / "fob.sqlite")
    before = {r["relpath"]: r["indexed_at"] for r in conn.execute("SELECT relpath, indexed_at FROM docs")}
    conn.close()
    time.sleep(1.1)  # 保证 indexed_at 秒级时间戳可见差异
    vault = root / "vaults" / "fenix"
    (vault / "10-Notes" / "NAS.md").write_text("# NAS\n\n管理地址已变更为 10.0.0.1。\n", encoding="utf-8")
    stats = _sync(root)
    assert stats["extracted"] == 1
    conn = store.connect(root / "index" / "fob.sqlite")
    after = {r["relpath"]: r["indexed_at"] for r in conn.execute("SELECT relpath, indexed_at FROM docs")}
    conn.close()
    assert after["10-Notes/NAS.md"] != before["10-Notes/NAS.md"]
    for k in ("10-Notes/网络.md", "40-References/guide.html"):
        assert after[k] == before[k], f"未变化文件 indexed_at 必须不变：{k}"


def test_touch_without_content_change_skips_reextract(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    vault = root / "vaults" / "fenix"
    p = vault / "10-Notes" / "NAS.md"
    os.utime(p, (time.time() + 100, time.time() + 100))  # 仅改 mtime
    stats = _sync(root)
    assert stats["content_unchanged"] == 1
    assert stats["extracted"] == 0


def test_deletion_cleans_all_tables(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    vault = root / "vaults" / "fenix"
    (vault / "10-Notes" / "NAS.md").unlink()
    _sync(root)
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    conn.row_factory = sqlite3.Row
    checks = {
        "docs": "SELECT COUNT(*) c FROM docs WHERE relpath=?",
        "passages": "SELECT COUNT(*) c FROM passages WHERE doc_id IN (SELECT doc_id FROM docs WHERE relpath=?)",
        "links": "SELECT COUNT(*) c FROM links WHERE src_relpath=?",
    }
    for name, q in checks.items():
        assert conn.execute(q, ("10-Notes/NAS.md",)).fetchone()["c"] == 0, f"{name} 未清理"
    # FTS / vecs 无孤儿行
    orphans = conn.execute(
        "SELECT COUNT(*) c FROM fts_lex WHERE pid NOT IN (SELECT pid FROM passages)"
    ).fetchone()["c"]
    assert orphans == 0
    orphans_tri = conn.execute(
        "SELECT COUNT(*) c FROM fts_tri WHERE pid NOT IN (SELECT pid FROM passages)"
    ).fetchone()["c"]
    assert orphans_tri == 0
    conn.close()


def test_skip_hidden_and_config_dirs(tmp_path: Path) -> None:
    files = _files(None)
    files[".obsidian/app.json"] = "{}"
    files[".trash/废稿.md"] = "废弃"
    files[".hidden.md"] = "隐藏"
    files["index/junk.txt"] = "junk"
    root = _make_disk(tmp_path, files)
    _sync(root)
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    rels = {r[0] for r in conn.execute("SELECT relpath FROM docs")}
    conn.close()
    assert "10-Notes/网络.md" in rels
    for bad in (".obsidian/app.json", ".trash/废稿.md", ".hidden.md", "index/junk.txt"):
        assert bad not in rels, f"跳过清单失效：{bad}"


def test_fts_content_correct(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    # 两字中文词走 fts_lex：管理员账号 → 账号
    rows = conn.execute(
        "SELECT p.text FROM passages p JOIN fts_lex f ON f.pid=p.pid WHERE fts_lex MATCH ?",
        ('"账号"',),
    ).fetchall()
    assert rows, "两字中文词必须经 fts_lex 命中"
    assert any("管理员账号" in r[0] for r in rows)
    # body_tokens 为分词形态
    row = conn.execute("SELECT body_tokens FROM fts_lex LIMIT 1").fetchone()
    assert " " in row[0]
    conn.close()


def test_rebuild_keeps_counts(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    conn = store.connect(root / "index" / "fob.sqlite")
    d1, p1 = store.count_docs(conn), store.count_passages(conn)
    conn.close()
    _sync(root, rebuild=True)
    conn = store.connect(root / "index" / "fob.sqlite")
    d2, p2 = store.count_docs(conn), store.count_passages(conn)
    conn.close()
    assert (d1, p1) == (d2, p2), "--rebuild 后 docs 与 passages 行数必须一致"


# ── 向量 ────────────────────────────────────────────────────────────
def test_fake_embedder_writes_vec_rows(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    emb = FakeEmbedder()
    stats = _sync(root, embedder=emb)
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    npass = conn.execute("SELECT COUNT(*) c FROM passages").fetchone()[0]
    nvec = conn.execute("SELECT COUNT(*) c FROM vecs").fetchone()[0]
    model = conn.execute("SELECT value FROM meta WHERE key='embeddings'").fetchone()[0]
    conn.close()
    assert npass > 0
    assert nvec == npass, "vecs 行数必须等于 passages 行数"
    assert model == emb.name


def test_model_missing_degrades_without_torch(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    env = {
        **os.environ,
        "PYTHONPATH": str(REPO_ROOT),
        "FENIX_OBSIDIAN_EMBED_MODEL": "none",
        "HOME": str(tmp_path),
    }
    code = (
        "import sys;"
        f"sys.path.insert(0, {str(REPO_ROOT)!r});"
        "from pathlib import Path;"
        f"root = Path({str(root)!r});"
        "from fob.index import store, sync;"
        "conn = store.create_db(root / 'index' / 'fob.sqlite');"
        "stats = sync.sync_disk(root, conn, embedder=None);"
        "print('TORCH=' + str('torch' in sys.modules));"
        "print('EMB=' + stats['embeddings']);"
        "print('DOCS=' + str(stats['docs']))"
    )
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "TORCH=False" in r.stdout, "未启用向量时不得 import torch"
    assert "EMB=disabled" in r.stdout
    assert "DOCS=9" in r.stdout


# ── 有界同步阈值 ────────────────────────────────────────────────────
def test_ensure_ready_threshold(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    vault = root / "vaults" / "fenix"
    # 新增 300 个文件 → 超阈值，拒不同步
    for i in range(300):
        p = vault / "00-Inbox" / f"note-{i}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# 笔记 {i}\n\n内容 {i}\n", encoding="utf-8")
    conn = store.connect(root / "index" / "fob.sqlite")
    try:
        ok, n = sync.ensure_ready(root, conn)
        assert ok is False and n == 300
        # 删掉到阈值以内 → 就地同步成功
        for i in range(260):
            (vault / "00-Inbox" / f"note-{i}.md").unlink()
        ok2, n2 = sync.ensure_ready(root, conn)
        assert ok2 is True and n2 == 40
    finally:
        conn.close()


# ── watcher ─────────────────────────────────────────────────────────
def test_watcher_picks_up_new_file_within_two_cycles(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, _files(root=None))
    _sync(root)
    from fob.index.watcher import DiskWatcher

    w = DiskWatcher(root, interval=0.5)
    w.sync_once()  # 基线
    vault = root / "vaults" / "fenix"
    (vault / "10-Notes" / "新关键词.md").write_text("# 新关键词\n\n这是一段独特的蓝鲸考拉文本。\n", encoding="utf-8")
    w.sync_once()
    conn = sqlite3.connect(root / "index" / "fob.sqlite")
    rows = conn.execute(
        "SELECT p.text FROM passages p JOIN fts_lex f ON f.pid=p.pid WHERE fts_lex MATCH ?",
        ('"考拉"',),
    ).fetchall()
    conn.close()
    w.stop()
    assert rows, "watcher 同步后新文件必须可查"
