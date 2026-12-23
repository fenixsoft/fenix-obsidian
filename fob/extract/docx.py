"""DOCX 抽取：段落 + 表格（转 ` | ` 分隔行），按样式识别标题构造 heading_path。"""

from __future__ import annotations

import re
from pathlib import Path

from .base import ExtractResult, Passage

_HEADING_STYLE_RE = re.compile(r"^(?:Heading|标题)\s*(\d)", re.IGNORECASE)


def _iter_blocks(doc):
    """按文档顺序产出 Paragraph 与 Table。python-docx >= 1.1 有 iter_inner_content。"""
    iter_inner = getattr(doc, "iter_inner_content", None)
    if iter_inner is not None:
        yield from iter_inner()
        return
    # 旧版回退：基于 body XML 顺序
    from docx.document import Document as _Doc
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = doc.element.body
    for child in body.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, doc)
        elif child.tag.endswith("}tbl"):
            yield Table(child, doc)


class DocxExtractor:
    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() == ".docx"

    def extract(self, path: Path) -> ExtractResult:
        import docx as docx_mod

        result = ExtractResult()
        try:
            d = docx_mod.Document(str(path))
        except Exception as e:
            result.status = "error"
            result.error = f"打开失败：{e}"
            return result

        heading_stack: list[tuple[int, str]] = []
        para_no = 0

        def current_chain(title: str) -> list[str]:
            return [t for _, t in heading_stack] + ([title] if title else [])

        for block in _iter_blocks(d):
            style_name = getattr(getattr(block, "style", None), "name", "") or ""
            m = _HEADING_STYLE_RE.match(style_name)
            if m:  # 标题段
                level = int(m.group(1))
                title = block.text.strip()
                heading_stack = [h for h in heading_stack if h[0] < level]
                heading_stack.append((level, title))
                if title:
                    para_no += 1
                    result.passages.append(
                        Passage(text=title, locator={"para": para_no}, heading_path=current_chain(title))
                    )
                continue
            if hasattr(block, "text"):  # 普通段落
                text = block.text.strip()
                if not text:
                    continue
                para_no += 1
                result.passages.append(
                    Passage(text=text, locator={"para": para_no}, heading_path=[t for _, t in heading_stack])
                )
            else:  # 表格
                rows = []
                for row in block.rows:
                    rows.append(" | ".join(cell.text.strip() for cell in row.cells))
                text = "\n".join(rows).strip()
                if text:
                    para_no += 1
                    result.passages.append(
                        Passage(text=text, locator={"para": para_no, "table": True}, heading_path=[t for _, t in heading_stack])
                    )

        core_title = (d.core_properties.title or "").strip() if d.core_properties else ""
        result.title = core_title or path.stem
        return result
