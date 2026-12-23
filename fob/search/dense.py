"""向量检索：numpy 暴力余弦，取 top 3k；仅当嵌入器可用且 vecs 非空时参与。"""

from __future__ import annotations

import sqlite3

TOP_K = 3000


def search_dense(conn: sqlite3.Connection, embedder, query: str, top_k: int = TOP_K) -> list[dict]:
    """返回 [{pid, score(余弦), rank}]，按余弦降序。vecs 为空或嵌入器缺失返回空列表。"""
    if embedder is None:
        return []
    import numpy as np

    rows = conn.execute("SELECT pid, blob FROM vecs WHERE model=?", (embedder.name,)).fetchall()
    if not rows:
        return []
    q = np.asarray(embedder.encode([query]), dtype="float32")[0]
    qnorm = float(np.linalg.norm(q)) or 1.0
    pids = [int(r["pid"]) for r in rows]
    mat = np.stack([np.frombuffer(r["blob"], dtype="float32") for r in rows])
    norms = np.linalg.norm(mat, axis=1)
    norms[norms == 0] = 1.0
    sims = (mat @ q) / (norms * qnorm)
    k = min(top_k, len(pids))
    idx = np.argsort(-sims)[:k]
    out: list[dict] = []
    for i in idx:
        s = float(sims[i])
        if s <= 0:
            break  # 余弦 ≤0 无检索价值，截断
        out.append({"pid": pids[i], "score": s})
    for i, item in enumerate(out, start=1):
        item["rank"] = i
    return out
