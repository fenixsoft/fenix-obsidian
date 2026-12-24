"""read / render / list / tags / links / backlinks / open / add 与路径穿越防护。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fob.errors import FobError
from fob.index import store, sync
from fob import read as read_mod
from tests.cli_runner import run_fob
from tests.fixtures.make_fixtures import make_pdf


def _disk_with_fixtures(tmp_path: Path) -> tuple[Path, object, Path]:
    from fob.init import init_disk

    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    vault = root / "vaults" / "fenix"
    make_pdf(vault / "40-References" / "架构文档.pdf")
    (vault / "10-Notes").mkdir(parents=True, exist_ok=True)
    (vault / "10-Notes" / "网络.md").write_text(
        "---\ntitle: 网络笔记\ntags:\n  - 服务器\n---\n\n# 网络\n\n## 部署\n\n部署段落内容。\n\n## 备份\n\n备份段落内容。\n",
        encoding="utf-8",
    )
    (vault / "10-Notes" / "A.md").write_text("A 引用 [[B]] 与 [[NAS]]\n", encoding="utf-8")
    (vault / "10-Notes" / "B.md").write_text("# B\n\n被 A 引用。\n", encoding="utf-8")
    (vault / "10-Notes" / "tagged.md").write_text(
        "---\ntags:\n  - 家庭\n---\n\n# T\n\n这里有 #内联标签 出现。\n",
        encoding="utf-8",
    )
    conn = store.create_db(root / "index" / "fob.sqlite")
    sync.sync_disk(root, conn)
    return root, conn, vault


# ── read ────────────────────────────────────────────────────────────
def test_read_pdf_page(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.read_content(vault, "40-References/架构文档.pdf", page=2)
        assert res["locator"] == {"page": 2}
        assert "192.168.1.10" in res["text"]
        assert res["truncated"] is False
    finally:
        conn.close()


def test_read_md_section(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.read_content(vault, "10-Notes/网络.md", section="部署")
        assert "部署段落内容" in res["text"]
        assert "备份段落内容" not in res["text"], "section 不得跨入同级标题"
    finally:
        conn.close()


def test_read_by_passage_from_index(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.read_content(vault, "10-Notes/网络.md", passage_no=1, conn=conn)
        assert res["text"]
        assert "passage" in res["locator"]
        with pytest.raises(FobError) as ei:
            read_mod.read_content(vault, "10-Notes/网络.md", passage_no=999, conn=conn)
        assert ei.value.code == "not_found"
    finally:
        conn.close()


def test_read_lines_and_max_chars(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.read_content(vault, "10-Notes/网络.md", lines=(1, 2))
        assert "title" in res["text"]
        res2 = read_mod.read_content(vault, "10-Notes/网络.md", max_chars=10)
        assert res2["truncated"] is True
        assert len(res2["text"]) == 10
        assert res2["next_locator"]
    finally:
        conn.close()


def test_read_needs_ocr_page(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        with pytest.raises(FobError) as ei:
            read_mod.read_content(vault, "40-References/架构文档.pdf", page=3)
        assert ei.value.code == "needs_ocr"
    finally:
        conn.close()


def test_path_traversal_blocked(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        with pytest.raises(FobError) as ei:
            read_mod.read_content(vault, "../../etc/passwd")
        assert ei.value.code == "invalid_path"
        # 兄弟目录前缀攻击
        evil = vault.parent / "vault-evil"
        evil.mkdir()
        (evil / "x.md").write_text("secret", encoding="utf-8")
        with pytest.raises(FobError):
            read_mod.read_content(vault, "../vault-evil/x.md")
    finally:
        conn.close()


# ── render ──────────────────────────────────────────────────────────
def test_render_pdf_page_png(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        out = tmp_path / "out" / "p1.png"
        res = read_mod.render_page(vault, "40-References/架构文档.pdf", 1, out)
        assert res["ok"] is True
        data = out.read_bytes()
        assert data[:4] == b"\x89PNG", "PNG 文件头 89 50 4E 47"
        assert res["width"] >= 1000, f"渲染宽度应 ≥1000px，实际 {res['width']}"
    finally:
        conn.close()


# ── list / tags / links ─────────────────────────────────────────────
def test_list_filters(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.list_docs(conn, ext="md")
        assert all(f["ext"] == "md" for f in res["files"])
        res2 = read_mod.list_docs(conn, path="10-Notes")
        assert all(f["relpath"].startswith("10-Notes") for f in res2["files"])
        res3 = read_mod.list_docs(conn, tag="服务器")
        assert any(f["relpath"] == "10-Notes/网络.md" for f in res3["files"])
        by_title = read_mod.list_docs(conn, sort="title", limit=2)
        assert len(by_title["files"]) == 2
    finally:
        conn.close()


def test_tags_frontmatter_and_inline(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.collect_tags(conn)
        tags = {t["tag"]: t["count"] for t in res["tags"]}
        assert tags.get("服务器") == 1, "frontmatter tags 必须统计"
        assert tags.get("内联标签") == 1, "正文 #标签 必须统计"
        assert tags.get("家庭") == 1
        # 标题行不应被算作标签
        assert "B" not in tags
    finally:
        conn.close()


def test_links_and_backlinks(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        out = read_mod.links_of(conn, "10-Notes/A.md")
        targets = {l["target"] for l in out["links"]}
        assert {"B", "NAS"} <= targets
        assert out["links"][0].get("resolved") is not None or True
        resolved = {l["target"]: l["resolved"] for l in out["links"]}
        assert resolved.get("B") == "10-Notes/B.md"
        back = read_mod.backlinks_of(conn, "10-Notes/B.md")
        assert "10-Notes/A.md" in back["backlinks"], "backlinks B.md 必须含 A.md"
    finally:
        conn.close()


# ── open ────────────────────────────────────────────────────────────
def test_open_deep_link(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    conn.close()
    url = read_mod.open_url(root, "40-References/架构文档.pdf", "local")
    assert url.startswith("http://127.0.0.1:27125/vault/")
    assert url.endswith("40-References/架构文档.pdf")
    # registry 存在时使用注册的 vault id
    reg = root / "viewer" / "registry.json"
    reg.write_text(json.dumps({"vaults": [{"id": "abc123", "path": str(root / "vaults" / "fenix"), "name": "fenix"}]}), encoding="utf-8")
    url2 = read_mod.open_url(root, "40-References/架构文档.pdf", "local")
    assert "/vault/abc123/" in url2


def test_open_deep_link_markport_registry_shape(tmp_path: Path) -> None:
    """markport 实际落盘的 registry.json 形态（VaultRegistry.save）：{id: {path, ts, open}}，
    值是 dict 而非 path 字符串——深链必须解析出真实 id，而不是回退到 vault 名。"""
    root, conn, vault = _disk_with_fixtures(tmp_path)
    conn.close()
    reg = root / "viewer" / "registry.json"
    reg.write_text(
        json.dumps({"9ffdec0e182cad44": {"path": str(root / "vaults" / "fenix"), "ts": 1798080384385, "open": True}}),
        encoding="utf-8",
    )
    url = read_mod.open_url(root, "40-References/架构文档.pdf", "local")
    assert "/vault/9ffdec0e182cad44/" in url


# ── add ─────────────────────────────────────────────────────────────
def test_add_copy_and_dedup(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        src = tmp_path / "src.txt"
        src.write_text("要拷入的资料内容", encoding="utf-8")
        res = read_mod.add_to_vault(root, conn, source=src, sync_fn=lambda: sync.sync_disk(root, conn))
        assert res["added"], "首次 add 必须拷入"
        assert (vault / "00-Inbox" / "src.txt").is_file()
        # 相同内容再次 add → 去重
        res2 = read_mod.add_to_vault(root, conn, source=src)
        assert res2["duplicates"] and not res2["added"]
        # 新增内容可被检索
        sync.sync_disk(root, conn)
        from fob.search import pipeline

        hits = pipeline.search(conn, "要拷入的资料内容")["hits"]
        assert hits, "add 后必须可检索"
    finally:
        conn.close()


def test_add_text_note(tmp_path: Path) -> None:
    root, conn, vault = _disk_with_fixtures(tmp_path)
    try:
        res = read_mod.add_to_vault(root, conn, source=None, title="会议纪要", text="纪要正文内容")
        assert res["added"]
        new = res["added"][0]
        assert new.startswith("00-Inbox/")
        content = (vault / new).read_text(encoding="utf-8")
        assert "title: 会议纪要" in content
        assert "纪要正文内容" in content
    finally:
        conn.close()


# ── CLI 集成 ────────────────────────────────────────────────────────
def test_cli_read_and_open(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    r = run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    assert r.returncode == 0
    vault = mount / "fenix-obsidian" / "vaults" / "fenix"
    (vault / "40-References").mkdir(parents=True, exist_ok=True)
    make_pdf(vault / "40-References" / "文档.pdf")
    r = run_fob(["read", "40-References/文档.pdf", "--page", "2"], home=home, vault_path=mount)
    assert r.returncode == 0, r.stderr + r.stdout
    data = json.loads(r.stdout)
    assert data["locator"]["page"] == 2
    assert "192.168.1.10" in data["text"]
    assert data["truncated"] is False
    r = run_fob(["open", "40-References/文档.pdf"], home=home, vault_path=mount)
    data = json.loads(r.stdout)
    assert data["url"].startswith("http://127.0.0.1:27125/vault/")
    assert data["url"].endswith("40-References/文档.pdf")


def test_cli_traversal_rejected(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    r = run_fob(["read", "../../etc/passwd"], home=home, vault_path=mount)
    assert r.returncode == 1
    data = json.loads(r.stdout)
    assert data["error"]["code"] == "invalid_path"


def test_cli_add_and_list(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    src = tmp_path / "note.md"
    src.write_text("# 拷入笔记\n\n独特考拉文本。\n", encoding="utf-8")
    r = run_fob(["add", str(src)], home=home, vault_path=mount)
    assert r.returncode == 0, r.stderr + r.stdout
    data = json.loads(r.stdout)
    assert data["added"] == ["00-Inbox/note.md"]
    r = run_fob(["list"], home=home, vault_path=mount)
    data = json.loads(r.stdout)
    assert any(f["relpath"] == "00-Inbox/note.md" for f in data["files"])
    r = run_fob(["tags"], home=home, vault_path=mount)
    data = json.loads(r.stdout)
    assert isinstance(data["tags"], list)
