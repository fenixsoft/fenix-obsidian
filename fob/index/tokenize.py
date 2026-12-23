"""jieba 预分词：`cut_for_search`、ASCII 小写化、空格连接；索引与查询 MUST 同源。"""

from __future__ import annotations

import logging

import jieba

jieba.setLogLevel(logging.ERROR)

_ASCII_TOKEN_RE = jieba  # 保持模块级单例（首次加载 ~1s，服务端启动预热）


def tokenize(text: str) -> str:
    """分词为 FTS5 可用的空格连接形态。ASCII 词元小写化（大小写归一）。"""
    out: list[str] = []
    for tok in jieba.cut_for_search(text or ""):
        t = tok.strip()
        if not t:
            continue
        if t.isascii():
            t = t.lower()
        out.append(t)
    return " ".join(out)


def query_terms(text: str) -> list[str]:
    """查询侧：返回词元列表（与索引同一分词器）。"""
    return [t for t in tokenize(text).split(" ") if t]


def match_query(text: str, operator: str = "AND") -> str:
    """构造 FTS5 MATCH 表达式：默认隐式 AND（空格连接），放宽时 OR。"""
    terms = query_terms(text)
    if not terms:
        return ""
    sep = " OR " if operator == "OR" else " "
    return sep.join(f'"{t}"' for t in terms)
