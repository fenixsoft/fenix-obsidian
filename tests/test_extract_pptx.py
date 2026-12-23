"""PPTX 抽取：逐页幻灯片 locator.slide、备注并入第 3 页。"""

from __future__ import annotations

from pathlib import Path

from fob.extract import PptxExtractor


def test_five_slides_with_notes(fixture_vault: Path) -> None:
    p = fixture_vault / "40-References" / "凤凰架构.pptx"
    res = PptxExtractor().extract(p)
    assert res.status == "ok"
    assert len(res.passages) == 5
    assert [ps.locator["slide"] for ps in res.passages] == [1, 2, 3, 4, 5]
    third = res.passages[2]
    assert "备注：微服务拆分的第一原则是团队规模。" in third.text
    assert third.heading_path == ["微服务架构"]


def test_titles_in_heading_path(fixture_vault: Path) -> None:
    p = fixture_vault / "40-References" / "凤凰架构.pptx"
    res = PptxExtractor().extract(p)
    assert res.passages[0].heading_path == ["凤凰架构总览"]
