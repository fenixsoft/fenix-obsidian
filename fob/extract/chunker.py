"""长段落切块：> 500 字（CJK 计 1）切成多块，相邻块重叠 50 字，locator 追加 chunk: "k/n"。"""

from __future__ import annotations

from .base import Passage

CHUNK_CHARS = 500
OVERLAP = 50


def split_text(text: str, max_chars: int = CHUNK_CHARS, overlap: int = OVERLAP) -> list[str]:
    n = len(text)
    if n <= max_chars:
        return [text]
    step = max(1, max_chars - overlap)
    out: list[str] = []
    start = 0
    while start < n:
        end = min(start + max_chars, n)
        out.append(text[start:end])
        if end >= n:
            break
        start += step
    return out


def chunk_passages(
    passages: list[Passage],
    max_chars: int = CHUNK_CHARS,
    overlap: int = OVERLAP,
) -> list[Passage]:
    """对超长段落切块并标注 chunk: "k/n"；不足 max_chars 的段落原样保留。"""
    out: list[Passage] = []
    for p in passages:
        pieces = split_text(p.text, max_chars, overlap)
        if len(pieces) <= 1:
            out.append(p)
            continue
        total = len(pieces)
        for k, piece in enumerate(pieces, start=1):
            out.append(
                Passage(
                    text=piece,
                    locator={**p.locator, "chunk": f"{k}/{total}"},
                    heading_path=list(p.heading_path),
                    flags=list(p.flags),
                )
            )
    return out
