"""PDF 抽取：逐页段落、needs_ocr 标记。"""

from __future__ import annotations

from pathlib import Path

from fob.extract import PdfExtractor


def test_three_pages_with_locators(fixture_vault: Path) -> None:
    p = fixture_vault / "40-References" / "架构文档.pdf"
    res = PdfExtractor().extract(p)
    assert res.status == "ok"
    assert len(res.passages) == 3
    assert [ps.locator["page"] for ps in res.passages] == [1, 2, 3]
    assert "NAS" in res.passages[0].text


def test_page_without_text_layer_gets_needs_ocr(fixture_vault: Path) -> None:
    p = fixture_vault / "40-References" / "架构文档.pdf"
    res = PdfExtractor().extract(p)
    third = res.passages[2]
    assert third.text == ""
    assert "needs_ocr" in third.flags
