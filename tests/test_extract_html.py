"""HTML 抽取：title、去 script/nav/footer、h1–h6 切分。"""

from __future__ import annotations

from pathlib import Path

from fob.extract import HtmlExtractor


def test_title_and_sections(fixture_vault: Path) -> None:
    p = fixture_vault / "40-References" / "凤凰架构指南.html"
    res = HtmlExtractor().extract(p)
    assert res.status == "ok"
    assert res.title == "凤凰架构部署指南"
    all_text = "\n".join(ps.text for ps in res.passages)
    assert "MUST_NOT_APPEAR" not in all_text, "script / nav / footer 内容必须被剔除"
    first = res.passages[0]
    assert first.heading_path[0] == "凤凰架构部署指南"
    assert ("凤凰架构部署指南", "微服务") in [tuple(ps.heading_path) for ps in res.passages]
    assert "单体架构部署" in all_text


def test_htm_extension_supported(tmp_path: Path) -> None:
    p = tmp_path / "page.htm"
    p.write_text("<html><head><title>T</title></head><body><p>hi</p></body></html>", encoding="utf-8")
    res = HtmlExtractor().extract(p)
    assert res.status == "ok"
    assert res.passages
