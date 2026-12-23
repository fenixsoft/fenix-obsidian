"""片段生成：以首个命中词为中心的 ±150 字窗口、«» 高亮、≤400 字、matched_terms。"""

from __future__ import annotations

import re

WINDOW = 150
MAX_LEN = 400

_PUNCT_RE = re.compile(r"^[\W_]+$", re.UNICODE)


def meaningful_terms(terms: list[str]) -> list[str]:
    """参与片段 / matched_terms 的词元：过滤纯标点与单字符碎片（如 jieba 切出的「.」）。"""
    return [t for t in terms if len(t) >= 2 and not _PUNCT_RE.match(t)]


def _find_hits(text: str, terms: list[str]) -> list[tuple[int, int, str]]:
    """所有词元出现位置（ASCII 不区分大小写）。"""
    hits: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for term in sorted({t for t in terms if t}, key=len, reverse=True):
        pattern = re.compile(re.escape(term), re.IGNORECASE if term.isascii() else 0)
        for m in pattern.finditer(text):
            hits.append((m.start(), m.end(), term))
            break  # 每个词元只需首个位置定窗；高亮时另行全窗替换
    return hits


def matched_terms(text: str, terms: list[str]) -> list[str]:
    """查询词元中实际出现在该段落的子集（保持查询顺序）。"""
    out: list[str] = []
    for term in terms:
        if not term:
            continue
        pattern = re.compile(re.escape(term), re.IGNORECASE if term.isascii() else 0)
        if pattern.search(text):
            out.append(term)
    return out


def make_snippet(text: str, terms: list[str], window: int = WINDOW, max_len: int = MAX_LEN) -> tuple[str, list[str]]:
    """返回 (snippet, matched_terms)。空文本或无命中时给开头 max_len 字。"""
    terms = meaningful_terms(terms)
    matched = matched_terms(text, terms)
    if not text:
        return "", matched
    hits = _find_hits(text, [t for t in matched])
    if hits:
        center = hits[0][0]
        start = max(0, center - window)
        end = min(len(text), center + window)
        raw = text[start:end]
    else:
        start, end = 0, min(max_len, len(text))
        raw = text[start:end]
    # 窗口内高亮（按词元长度降序替换；保留原文大小写）
    snippet = raw
    for term in sorted({t for t in matched}, key=len, reverse=True):
        pattern = re.compile(re.escape(term), re.IGNORECASE if term.isascii() else 0)
        snippet = pattern.sub(lambda m: f"«{m.group(0)}»", snippet)
    if len(snippet) > max_len:
        snippet = snippet[:max_len]
    if start > 0:
        snippet = "…" + snippet
    if end < len(text):
        snippet = snippet + "…"
    return snippet, matched
