"""PDF 抽取：PyMuPDF 逐页文本；无文本层的页面标记 needs_ocr 并保留空段落占位。"""

from __future__ import annotations

from pathlib import Path

from .base import ExtractResult, Passage

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except ImportError:  # pragma: no cover - 旧版 PyMuPDF
    import fitz  # type: ignore[no-redef]


class PdfExtractor:
    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() == ".pdf"

    def extract(self, path: Path) -> ExtractResult:
        result = ExtractResult()
        try:
            doc = fitz.open(str(path))
        except Exception as e:  # 损坏的 PDF：记 error，不中断索引
            result.status = "error"
            result.error = f"打开失败：{e}"
            return result
        try:
            result.title = (doc.metadata or {}).get("title") or path.stem
            for i, page in enumerate(doc, start=1):
                text = (page.get_text("text") or "").strip()
                if text:
                    result.passages.append(
                        Passage(text=text, locator={"page": i})
                    )
                else:
                    result.passages.append(
                        Passage(text="", locator={"page": i}, flags=["needs_ocr"])
                    )
        finally:
            doc.close()
        if not result.title:
            result.title = path.stem
        return result
