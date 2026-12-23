"""检索管线：词法 / trigram / 向量 / RRF / 过滤 / 分组 / 片段高亮。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fob.index import store, sync
from fob.index.embeddings import FakeEmbedder
from fob.search import fuse, pipeline, snippets
from tests.cli_runner import run_fob

FILES = {
    "10-Notes/网络.md": "# 网络笔记\n\n管理员账号记录在安全笔记里。\n",
    "10-Notes/NAS.md": "# NAS\n\n管理地址 192.168.1.10。\n",
    "10-Notes/硬件.md": "# 硬件清单\n\n工作站显卡 RTX4090，NAS 备份 nightly。\n",
    "00-Inbox/长文.md": "# 长文\n\n" + ("填充内容填充内容" * 300) + "关键词出现位置在末段附近。\n",
}


def _make_disk(tmp_path: Path) -> Path:
    from fob.init import init_disk

    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    vault = root / "vaults" / "fenix"
    for rel, content in FILES.items():
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


def _indexed_disk(tmp_path: Path, embedder=None) -> tuple[Path, object]:
    root = _make_disk(tmp_path)
    conn = store.create_db(root / "index" / "fob.sqlite")
    sync.sync_disk(root, conn, embedder=embedder)
    return root, conn


# ── 词法 ────────────────────────────────────────────────────────────
def test_two_char_chinese(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        res = pipeline.search(conn, "账号")
        assert res["hits"], "两字中文词必须命中（trigram 做不到）"
        assert any("管理员" in h.get("snippet", "") and "«账号»" in h.get("snippet", "") for h in res["hits"])
        assert "lex" in res["hits"][0]["sources"]
    finally:
        conn.close()


def test_title_weight_over_body(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        res = pipeline.search(conn, "NAS")
        rels = [h["relpath"] for h in res["hits"]]
        # 标题含 NAS 的文档（NAS.md title=NAS）应排在仅正文含 NAS 的硬件.md 之前
        assert rels.index("10-Notes/NAS.md") < rels.index("10-Notes/硬件.md")
    finally:
        conn.close()


# ── trigram ─────────────────────────────────────────────────────────
def test_trigram_ip_and_model(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        for q, needle in (("192.168.1.10", "192.168.1.10"), ("4090", "RTX4090")):
            res = pipeline.search(conn, q)
            assert res["hits"], f"{q} 必须经 trigram 命中"
            assert "tri" in res["hits"][0]["sources"], f"{q} 的 sources 必须含 tri"
            assert needle in res["hits"][0]["snippet"].replace("«", "").replace("»", "")
    finally:
        conn.close()


def test_multi_source_fusion(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        res = pipeline.search(conn, "NAS IP")
        sources_by_rel = {h["relpath"]: h["sources"] for h in res["hits"]}
        assert any("lex" in s for s in sources_by_rel.values())
        assert any("tri" in s for s in sources_by_rel.values())
        assert all("vec" not in s for s in sources_by_rel.values()), "未启用向量时不得出现 vec"
    finally:
        conn.close()


# ── 向量与强制词法 ──────────────────────────────────────────────────
def test_hybrid_mode_with_fake_embedder(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path, embedder=FakeEmbedder())
    try:
        res = pipeline.search(conn, "NAS 备份", embedder=FakeEmbedder())
        assert res["mode_used"] == "hybrid"
        assert any("vec" in h["sources"] for h in res["hits"])
        # 长文段落切块后 vecs 覆盖：查询末段附近的内容也能命中
        res2 = pipeline.search(conn, "关键词出现位置在末段附近", embedder=FakeEmbedder())
        assert any("长文" in h["relpath"] for h in res2["hits"])
    finally:
        conn.close()


def test_forced_lexical_skips_vec(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path, embedder=FakeEmbedder())
    try:
        res = pipeline.search(conn, "NAS", mode="lexical", embedder=FakeEmbedder())
        assert res["mode_used"] == "lexical"
        assert all("vec" not in h["sources"] for h in res["hits"])
    finally:
        conn.close()


# ── 过滤与分组 ──────────────────────────────────────────────────────
def test_ext_filter(tmp_path: Path) -> None:
    root = _make_disk(tmp_path)
    from tests.fixtures.make_fixtures import make_pdf

    make_pdf(root / "vaults" / "fenix" / "40-References" / "架构文档.pdf")
    conn = store.create_db(root / "index" / "fob.sqlite")
    try:
        sync.sync_disk(root, conn)
        res = pipeline.search(conn, "NAS", ext="pdf", limit=50)
        assert res["hits"], "pdf 过滤后仍应命中架构文档"
        assert all(h["ext"] == "pdf" for h in res["hits"])
    finally:
        conn.close()


def test_path_and_tag_filters(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        res = pipeline.search(conn, "NAS", path="10-Notes", limit=50)
        assert all(h["relpath"].startswith("10-Notes") for h in res["hits"])
        # tag：NAS.md 无 tags 属性；给硬件.md 加 frontmatter 不便，改用检索器单测 doc_has_tag
        from fob.search.pipeline import doc_has_tag

        assert doc_has_tag({"tags": ["服务器"]}, "", "服务器", "md")
        assert doc_has_tag({}, "正文里有 #家庭标签 一处", "家庭标签", "md")
        assert not doc_has_tag({}, "普通文本", "服务器", "md")
    finally:
        conn.close()


def test_group_by_doc(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        res = pipeline.search(conn, "NAS", limit=10, group_by_doc=True)
        counts = [h.get("doc_hit_count") for h in res["hits"]]
        assert all(c and c >= 1 for c in counts)
        rels = [h["relpath"] for h in res["hits"]]
        assert len(rels) == len(set(rels)), "分组后每篇文档至多一个片段"
    finally:
        conn.close()


# ── 片段 ────────────────────────────────────────────────────────────
def test_snippet_window_and_highlight(tmp_path: Path) -> None:
    root, conn = _indexed_disk(tmp_path)
    try:
        res = pipeline.search(conn, "关键词出现位置在末段附近")
        assert res["hits"]
        h = res["hits"][0]
        assert len(h["snippet"]) <= 400, "snippet 总长 ≤400"
        assert "«关键词»" in h["snippet"] or "«位置»" in h["snippet"]
        assert "text" not in h, "无 --full 时不返回 text"
        res_full = pipeline.search(conn, "关键词出现位置在末段附近", full=True)
        assert "text" in res_full["hits"][0]
    finally:
        conn.close()


def test_snippet_unit() -> None:
    text = "前导" * 100 + "目标词在这里" + "尾随" * 100
    snip, matched = snippets.make_snippet(text, ["目标词"])
    assert "«目标词»" in snip
    assert matched == ["目标词"]
    assert len(snip) <= 400
    # ASCII 大小写不敏感高亮、保留原文
    snip2, m2 = snippets.make_snippet("The RTX4090 GPU is here", ["rtx4090"])
    assert "«RTX4090»" in snip2
    # 纯标点词元被过滤
    _, m3 = snippets.make_snippet("192.168.1.10 地址", ["192.168", ".", "1.10"])
    assert "." not in m3


def test_rrf_fuse_unit() -> None:
    a = [{"pid": 1, "rank": 1}, {"pid": 2, "rank": 2}]
    b = [{"pid": 2, "rank": 1}, {"pid": 3, "rank": 2}]
    out = fuse.rrf_fuse([("lex", a), ("tri", b)])
    scores = {e["pid"]: e for e in out}
    # pid 2 在两路都靠前 → 总分最高
    assert out[0]["pid"] == 2
    assert scores[2]["sources"] == ["lex", "tri"]
    assert scores[1]["sources"] == ["lex"]
    k = fuse.RRF_K
    assert abs(scores[1]["score"] - (1 / (k + 1))) < 1e-9
    assert abs(scores[2]["score"] - (1 / (k + 2) + 1 / (k + 1))) < 1e-9


# ── CLI 集成（少量子进程场景） ─────────────────────────────────────
def test_cli_search_local_and_structure(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    r = run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    assert r.returncode == 0, r.stderr
    vault = mount / "fenix-obsidian" / "vaults" / "fenix"
    (vault / "00-Inbox").mkdir(parents=True, exist_ok=True)
    (vault / "00-Inbox" / "账号.md").write_text("管理员账号 admin\n", encoding="utf-8")
    r = run_fob(["search", "账号"], home=home, vault_path=mount)
    assert r.returncode == 0, r.stderr + r.stdout
    data = json.loads(r.stdout)
    assert data["_mode"] == "local"
    for key in ("query", "mode_used", "took_ms", "hits"):
        assert key in data
    for key in ("rank", "relpath", "title", "ext", "locator", "snippet", "score", "sources", "open_url"):
        assert key in data["hits"][0], f"hit 缺字段 {key}"


def test_cli_search_needs_index_threshold(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    vault = mount / "fenix-obsidian" / "vaults" / "fenix"
    (vault / "00-Inbox").mkdir(parents=True, exist_ok=True)
    run_fob(["index"], home=home, vault_path=mount)
    for i in range(300):
        (vault / "00-Inbox" / f"n{i}.md").write_text(f"内容 {i}\n", encoding="utf-8")
    r = run_fob(["search", "内容"], home=home, vault_path=mount)
    assert r.returncode == 1
    data = json.loads(r.stdout)
    assert data["error"]["code"] == "needs_index"
    assert "fob index" in data["error"]["hint"]


def test_cli_search_auto_syncs_small_changes(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    r = run_fob(["search", "蓝鲸考拉"], home=home, vault_path=mount)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["hits"] == []
    # 新增 1 个文件 → search 前自动同步并命中
    vault = mount / "fenix-obsidian" / "vaults" / "fenix"
    (vault / "00-Inbox").mkdir(parents=True, exist_ok=True)
    (vault / "00-Inbox" / "新.md").write_text("蓝鲸考拉是独特的文本。\n", encoding="utf-8")
    r = run_fob(["search", "蓝鲸考拉"], home=home, vault_path=mount)
    data = json.loads(r.stdout)
    assert data["hits"], "少量变化必须自动同步后命中"


def test_cli_search_ext_filter(iso_home: Path, tmp_path: Path) -> None:
    mount = tmp_path / "usb"
    mount.mkdir()
    home = tmp_path / "home"
    run_fob(["init", "--disk", str(mount), "--name", "fenix"], home=home)
    vault = mount / "fenix-obsidian" / "vaults" / "fenix"
    (vault / "40-References").mkdir(parents=True, exist_ok=True)
    from tests.fixtures.make_fixtures import make_pdf

    make_pdf(vault / "40-References" / "架构文档.pdf")
    r = run_fob(["search", "NAS", "--ext", "pdf", "--limit", "50"], home=home, vault_path=mount)
    assert r.returncode == 0, r.stderr + r.stdout
    data = json.loads(r.stdout)
    assert data["hits"], "ext=pdf 过滤应命中 pdf"
    assert all(h["ext"] == "pdf" for h in data["hits"])
