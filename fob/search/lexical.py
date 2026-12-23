"""词法检索：fts_lex（jieba 预分词 BM25，AND→OR 放宽）与 fts_tri（≥3 字子串）。"""

from __future__ import annotations

import sqlite3

from ..index import tokenize

LEX_POOL = 200  # 参与融合的候选池上限（个人库规模足够）


def search_lex(conn: sqlite3.Connection, query: str, limit: int = LEX_POOL) -> list[dict]:
    """jieba 词法：先全词元 AND，命中不足 limit 放宽为 OR。返回 [{pid, rank}]（1 起名次）。"""
    if not tokenize.query_terms(query):
        return []
    out: list[dict] = []
    seen: set[int] = set()
    for op in ("AND", "OR"):
        match = tokenize.match_query(query, operator=op)
        if not match:
            continue
        rows = conn.execute(
            "SELECT pid, bm25(fts_lex, 10.0, 4.0, 1.0) AS rank_score "
            "FROM fts_lex WHERE fts_lex MATCH ? "
            "ORDER BY rank_score ASC, pid ASC LIMIT ?",
            (match, limit),
        ).fetchall()
        for row in rows:
            pid = int(row["pid"])
            if pid not in seen:
                seen.add(pid)
                out.append({"pid": pid, "score": float(row["rank_score"])})
        if len(out) >= limit:
            break
    out = out[:limit]
    for i, item in enumerate(out, start=1):
        item["rank"] = i
    return out


def tri_fragments(query: str) -> list[str]:
    """查询中 ≥3 字符的连续片段（原文分词 + jieba 词元，去重保序）。"""
    frags: list[str] = []
    for word in query.split():
        w = word.strip()
        if len(w) >= 3 and w not in frags:
            frags.append(w)
    for tok in tokenize.query_terms(query):
        if len(tok) >= 3 and tok not in frags:
            frags.append(tok)
    return frags


def search_tri(conn: sqlite3.Connection, query: str, limit: int = LEX_POOL) -> list[dict]:
    """trigram 子串：IP / 型号 / 编号 / 英文子串。无 ≥3 字片段返回空。"""
    frags = tri_fragments(query)
    if not frags:
        return []
    match = " OR ".join(f'"{f}"' for f in frags)
    rows = conn.execute(
        "SELECT pid, bm25(fts_tri) AS rank_score "
        "FROM fts_tri WHERE fts_tri MATCH ? "
        "ORDER BY rank_score ASC, pid ASC LIMIT ?",
        (match, limit),
    ).fetchall()
    out = [{"pid": int(r["pid"]), "score": float(r["rank_score"]), "rank": i + 1} for i, r in enumerate(rows)]
    return out
