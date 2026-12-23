"""Markdown 抽取：标题切分、frontmatter 属性、wikilink 解析。"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from .base import ExtractResult, Passage

FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
WIKILINK_RE = re.compile(r"\[\[([^\]\[]+)\]\]")


def parse_wikilink(inner: str) -> tuple[str, str]:
    """`[[target|alias]]` / `[[target#heading]]` → (target, alias_text)。"""
    target, _, alias = inner.partition("|")
    target = target.split("#", 1)[0].strip()
    text = alias.strip() or target
    return target, text


def extract_links(text: str) -> list[dict]:
    links: list[dict] = []
    seen: set[str] = set()
    for m in WIKILINK_RE.finditer(text):
        target, display = parse_wikilink(m.group(1))
        if target and target not in seen:
            seen.add(target)
            links.append({"target": target, "text": display})
    return links


class MarkdownExtractor:
    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() == ".md"

    def extract(self, path: Path) -> ExtractResult:
        raw = path.read_text(encoding="utf-8", errors="replace")
        result = ExtractResult()
        body = raw

        # frontmatter
        fm_match = FM_RE.match(raw)
        if fm_match:
            body = raw[fm_match.end():]
            try:
                props = yaml.safe_load(fm_match.group(1)) or {}
            except yaml.YAMLError:
                props = {}
            if isinstance(props, dict):
                result.props = props
                result.title = str(props.get("title") or "")
                result.passages.append(
                    Passage(
                        text=yaml.safe_dump(props, allow_unicode=True, sort_keys=False).strip(),
                        locator={"frontmatter": True},
                    )
                )

        # 标题切分：heading 链一路维护
        heading_stack: list[tuple[int, str]] = []
        current: list[str] = []
        buf: list[str] = []

        def flush() -> None:
            text = "\n".join(buf).strip()
            buf.clear()
            if not text:
                return
            result.passages.append(
                Passage(
                    text=text,
                    locator={"para": len(result.passages)},
                    heading_path=list(current),
                )
            )

        for line in body.splitlines():
            m = HEADING_RE.match(line.strip())
            if m:
                flush()
                level = len(m.group(1))
                title = m.group(2).strip()
                heading_stack = [h for h in heading_stack if h[0] < level]
                heading_stack.append((level, title))
                current = [t for _, t in heading_stack]
                # 标题行不入正文文本：标题词由 heading_path / fts_lex.heading_tokens 覆盖，
                # 也避免正文 #标签 统计把标题误报为标签
                continue
            buf.append(line)
        flush()

        if not result.title:
            result.title = path.stem
        result.links = extract_links(raw)
        return result
