"""PPTX 抽取：按幻灯片提取标题 + 正文 + 备注，locator 为 {"slide": n}。"""

from __future__ import annotations

from pathlib import Path

from .base import ExtractResult, Passage


class PptxExtractor:
    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() == ".pptx"

    def extract(self, path: Path) -> ExtractResult:
        from pptx import Presentation

        result = ExtractResult()
        try:
            prs = Presentation(str(path))
        except Exception as e:
            result.status = "error"
            result.error = f"打开失败：{e}"
            return result

        for i, slide in enumerate(prs.slides, start=1):
            parts: list[str] = []
            title = ""
            try:
                if slide.shapes.title is not None and slide.shapes.title.text.strip():
                    title = slide.shapes.title.text.strip()
                    parts.append(title)
            except (AttributeError, IndexError):
                pass
            for shape in slide.shapes:
                if shape is getattr(slide.shapes, "title", None):
                    continue
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = "".join(run.text for run in para.runs).strip()
                        if t and t != title:
                            parts.append(t)
            notes = ""
            if slide.has_notes_slide:
                tf = slide.notes_slide.notes_text_frame
                notes = (tf.text or "").strip() if tf is not None else ""
            if notes:
                parts.append(f"备注：{notes}")
            text = "\n".join(parts).strip()
            result.passages.append(
                Passage(
                    text=text,
                    locator={"slide": i},
                    heading_path=[title] if title else [],
                    flags=["empty_slide"] if not text else [],
                )
            )
            if i == 1 and not result.title:
                result.title = title or path.stem
        if not result.title:
            result.title = path.stem
        return result
