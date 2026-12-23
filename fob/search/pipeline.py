"""检索管线：词法 → trigram → 向量（可选）→ RRF 融合 → 过滤 / 分组 → 片段与出处。"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

from ..index import tokenize
from . import dense, fuse, lexical, snippets

INLINE_TAG_RE = re.compile(r"(?:^|\s)#([^\s#《》»«]{1,48})")


def passage_rows(conn: sqlite3.Connection, pids: list[int]) -> dict[int, dict]:
    """按 pid 批量取段落与文档信息。"""
    out: dict[int, dict] = {}
    if not pids:
        return out
    qs = ",".join("?" for _ in pids)
    rows = conn.execute(
        "SELECT p.pid, p.ord, p.locator, p.heading_path, p.text, "
        "d.doc_id, d.relpath, d.ext, d.title, d.props, d.status "
        "FROM passages p JOIN docs d ON d.doc_id = p.doc_id "
        f"WHERE p.pid IN ({qs})",
        pids,
    ).fetchall()
    for r in rows:
        out[int(r["pid"])] = {
            "pid": int(r["pid"]),
            "ord": int(r["ord"]),
            "locator": json.loads(r["locator"] or "{}"),
            "heading_path": json.loads(r["heading_path"] or "[]"),
            "text": r["text"] or "",
            "relpath": r["relpath"],
            "ext": r["ext"],
            "title": r["title"],
            "props": json.loads(r["props"] or "{}"),
            "status": r["status"],
        }
    return out


def doc_has_tag(props: dict, text: str, tag: str, ext: str) -> bool:
    tags = props.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    if tag in tags:
        return True
    # 正文内联 #标签（仅 md）
    if ext == "md":
        for m in INLINE_TAG_RE.finditer(text or ""):
            if m.group(1).rstrip(".,，。;；") == tag:
                return True
    return False


def search(
    conn: sqlite3.Connection,
    query: str,
    limit: int = 10,
    ext: str | None = None,
    path: str | None = None,
    tag: str | None = None,
    mode: str = "auto",  # auto | lexical | hybrid
    group_by_doc: bool = False,
    full: bool = False,
    embedder=None,
    open_url_fn=None,
) -> dict:
    """完整检索管线。返回 fob-cli 契约的 search JSON（不含 _mode，由调用方补充）。"""
    t0 = time.perf_counter()
    terms = tokenize.query_terms(query)
    mode_used = "lexical"
    lists: list[tuple[str, list[dict]]] = []

    lex_hits = lexical.search_lex(conn, query)
    if lex_hits:
        lists.append(("lex", lex_hits))
    tri_hits = lexical.search_tri(conn, query)
    if tri_hits:
        lists.append(("tri", tri_hits))

    vec_hits: list[dict] = []
    if mode in ("auto", "hybrid") and embedder is not None:
        vec_hits = dense.search_dense(conn, embedder, query)
        if vec_hits:
            lists.append(("vec", vec_hits))
            mode_used = "hybrid"
    if not lists:
        return {
            "query": query,
            "mode_used": mode_used,
            "took_ms": int((time.perf_counter() - t0) * 1000),
            "hits": [],
        }

    fused = fuse.rrf_fuse(lists)
    pids = [e["pid"] for e in fused]
    rows = passage_rows(conn, pids)

    ext_filter = {e.strip().lstrip(".").lower() for e in ext.split(",")} if ext else None

    hits: list[dict] = []
    for entry in fused:
        info = rows.get(entry["pid"])
        if info is None:
            continue
        if ext_filter and info["ext"].lower() not in ext_filter:
            continue
        if path and not info["relpath"].startswith(path):
            continue
        if tag and not doc_has_tag(info["props"], info["text"], tag, info["ext"]):
            continue
        snippet, matched = snippets.make_snippet(info["text"], terms)
        hit = {
            "relpath": info["relpath"],
            "title": info["title"],
            "ext": info["ext"],
            "locator": info["locator"],
            "snippet": snippet,
            "score": round(entry["score"], 6),
            "sources": entry["sources"],
            "matched_terms": matched,
            "_ord": info["ord"],
        }
        if open_url_fn:
            hit["open_url"] = open_url_fn(info["relpath"], info["locator"])
        if full:
            hit["text"] = info["text"]
        hits.append(hit)
        if not group_by_doc and len(hits) >= limit:
            break

    if group_by_doc:
        by_doc: dict[str, list[dict]] = {}
        for h in hits:
            by_doc.setdefault(h["relpath"], []).append(h)
        limited: list[dict] = []
        per_doc = max(1, limit // max(1, len(by_doc)))
        for rel, hs in by_doc.items():
            limited.extend(hs[:per_doc])
        limited = limited[:limit]
        for h in limited:
            h["doc_hit_count"] = len(by_doc[h["relpath"]])
        hits = limited

    for rank, h in enumerate(hits, start=1):
        h["rank"] = rank
    ordered_keys = (
        "rank", "relpath", "title", "ext", "locator", "snippet", "score",
        "sources", "matched_terms", "open_url", "doc_hit_count", "text",
    )
    for h in hits:
        ordered = {k: h[k] for k in ordered_keys if k in h}
        h.clear()
        h.update(ordered)

    return {
        "query": query,
        "mode_used": mode_used,
        "took_ms": int((time.perf_counter() - t0) * 1000),
        "hits": hits,
    }
