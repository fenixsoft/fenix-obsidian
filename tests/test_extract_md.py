"""Markdown 抽取：frontmatter、标题切分、heading_path、wikilink。"""

from __future__ import annotations

from pathlib import Path

from fob.extract import MarkdownExtractor
from tests.fixtures.make_fixtures import make_md


def test_frontmatter_and_sections(fixture_vault: Path) -> None:
    p = fixture_vault / "10-Notes" / "家庭网络.md"
    res = MarkdownExtractor().extract(p)
    assert res.status == "ok"
    fm = [ps for ps in res.passages if ps.locator.get("frontmatter")]
    assert len(fm) == 1, "frontmatter 应单独成段"
    body = [ps for ps in res.passages if not ps.locator.get("frontmatter")]
    assert len(body) >= 2, "至少两个正文段（部署 / 备份）"
    assert res.props.get("tags") == ["服务器", "网络"]
    assert res.title == "家庭网络笔记"
    sections = {tuple(ps.heading_path) for ps in body}
    assert ("家庭网络", "部署") in sections
    assert ("家庭网络", "备份") in sections


def test_wikilinks(fixture_vault: Path) -> None:
    p = fixture_vault / "10-Notes" / "家庭网络.md"
    links = {l["target"]: l["text"] for l in MarkdownExtractor().extract(p).links}
    assert links.get("NAS") == "家里 NAS"
    assert "项目/凤凰架构" in links, "wikilink 目标应剥离 #标题"


def test_heading_levels_nest() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "n.md"
        p.write_text(
            "# 根\n\n## 子\n\n正文A\n\n### 更深\n\n正文B\n",
            encoding="utf-8",
        )
        res = MarkdownExtractor().extract(p)
        paths = [tuple(ps.heading_path) for ps in res.passages]
        assert ("根", "子") in paths
        assert ("根", "子", "更深") in paths
