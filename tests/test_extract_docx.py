"""DOCX 抽取：样式标题 heading_path、表格转 ` | ` 行。"""

from __future__ import annotations

from pathlib import Path

from fob.extract import DocxExtractor


def test_heading_and_table(fixture_vault: Path) -> None:
    p = fixture_vault / "40-References" / "部署手册.docx"
    res = DocxExtractor().extract(p)
    assert res.status == "ok"
    heading = [ps for ps in res.passages if "部署手册" in ps.heading_path]
    assert heading, "应存在 heading_path 含标题的标题段"
    table = [ps for ps in res.passages if ps.locator.get("table")]
    assert table, "表格应转换为段落"
    text = table[0].text
    for cell in ("主机", "端口", "网关", "27123"):
        assert cell in text, f"表格单元格 {cell} 未出现在表格段落"
    assert " | " in text
