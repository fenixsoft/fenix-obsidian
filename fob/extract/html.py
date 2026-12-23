"""HTML 抽取：<title> + 去 script/style/nav/footer 后的可见文本，按 h1–h6 切分。"""

from __future__ import annotations

import re
from pathlib import Path

from .base import ExtractResult, Passage

_SKIP_TAGS = ("script", "style", "nav", "footer", "noscript", "template")
_HEADING_TAGS = {f"h{i}" for i in range(1, 7)}


class HtmlExtractor:
    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() in (".html", ".htm")

    def extract(self, path: Path) -> ExtractResult:
        from bs4 import BeautifulSoup

        result = ExtractResult()
        soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
        for tag in soup.find_all(_SKIP_TAGS):
            tag.decompose()
        if soup.title and soup.title.string:
            result.title = soup.title.string.strip()
        result.title = result.title or path.stem

        heading_stack: list[tuple[int, str]] = []
        buf: list[str] = []

        def current_chain(title: str) -> list[str]:
            return [t for _, t in heading_stack] + ([title] if title else [])

        def flush() -> None:
            text = "\n".join(buf).strip()
            buf.clear()
            if not text:
                return
            result.passages.append(
                Passage(text=text, locator={"para": len(result.passages)}, heading_path=list(chain))
            )

        chain: list[str] = []
        for el in soup.find_all(True):
            name = el.name.lower()
            if name in _HEADING_TAGS:
                flush()
                level = int(name[1])
                title = el.get_text(" ", strip=True)
                heading_stack = [h for h in heading_stack if h[0] < level]
                heading_stack.append((level, title))
                chain = [t for _, t in heading_stack]
                # 标题文本由 heading_path / heading_tokens 覆盖，不重复入正文
                continue
            # 只取块级文本容器，避免重复取父容器全文
            if name in ("p", "li", "blockquote", "pre", "td", "th", "dt", "dd", "figcaption"):
                text = el.get_text(" ", strip=True)
                if text:
                    buf.append(text)
        flush()

        if not result.passages:
            text = soup.get_text(" ", strip=True)
            if text:
                result.passages.append(Passage(text=text, locator={"para": 0}))
        return result
