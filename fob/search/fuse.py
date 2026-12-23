"""RRF 融合（k=60）：多路召回按名次倒数融合，按段落去重，保留 sources[]。"""

from __future__ import annotations

RRF_K = 60


def rrf_fuse(result_lists: list[tuple[str, list[dict]]], k: int = RRF_K) -> list[dict]:
    """result_lists: [(source_name, [{pid, rank}...])...] → [{pid, score, sources}] 降序。

    score = Σ 1/(k + rank_i)，rank 为该路召回中的 1 起名次。
    """
    acc: dict[int, dict] = {}
    for source, items in result_lists:
        for item in items:
            pid = int(item["pid"])
            rank = int(item.get("rank", 1))
            contrib = 1.0 / (k + rank)
            entry = acc.setdefault(pid, {"pid": pid, "score": 0.0, "sources": []})
            entry["score"] += contrib
            if source not in entry["sources"]:
                entry["sources"].append(source)
    out = sorted(acc.values(), key=lambda e: (-e["score"], e["pid"]))
    return out
