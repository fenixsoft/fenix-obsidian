"""可降级的本地向量：bge-small-zh-v1.5 惰性加载；失败 / 禁用 → meta.embeddings=disabled。

MUST 是惰性的：未启用向量时绝不 import torch / transformers。
FENIX_OBSIDIAN_EMBED_MODEL=none 显式禁用；测试用 FakeEmbedder 注入确定性向量。
"""

from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path
from typing import Sequence

DEFAULT_MODEL = "BAAI/bge-small-zh-v1.5"
DIM = 512


class FakeEmbedder:
    """确定性哈希向量（测试用）：同文本同向量，不同文本近似正交。"""

    name = "fake:test"
    dim = 64

    def encode(self, texts: Sequence[str]):
        import numpy as np

        out = np.zeros((len(texts), self.dim), dtype="float32")
        for i, t in enumerate(texts):
            out[i] = self._one(t)
        return out

    def _one(self, text: str):
        import numpy as np

        v = np.zeros(self.dim, dtype="float32")
        for tok in (text or " ").split() or [""]:
            h = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(h[:4], "little") % self.dim
            sign = 1.0 if h[4] % 2 else -1.0
            v[idx] += sign
        norm = float(math.sqrt(float((v * v).sum())) or 1.0)
        return v / norm


class BgeEmbedder:
    """sentence-transformers 封装；load() 失败抛出由调用方降级。"""

    def __init__(self, model_name: str = DEFAULT_MODEL):
        self.name = model_name
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # 惰性：仅在启用时 import

            self._model = SentenceTransformer(self.name)

    def encode(self, texts: Sequence[str]):
        self._load()
        return self._model.encode(list(texts), batch_size=32, normalize_embeddings=True, show_progress_bar=False)


def embed_model_name() -> str:
    """生效的模型名：env 显式覆盖 > 盘级配置 > 默认。none / 0 / false → 禁用。"""
    env = os.environ.get("FENIX_OBSIDIAN_EMBED_MODEL")
    if env is not None:
        if env.strip().lower() in ("none", "0", "false", "off", ""):
            return ""
        return env.strip()
    return DEFAULT_MODEL


def get_embedder(root: Path | None = None, disk_cfg: dict | None = None, prefer_fake: bool = False):
    """按配置返回嵌入器；禁用或不可用时返回 None（调用方记 meta.embeddings=disabled）。

    prefer_fake=True 供测试注入 FakeEmbedder（不依赖模型与 torch）。
    """
    name = embed_model_name()
    if not name:
        return None
    if disk_cfg is not None:
        emb_cfg = (disk_cfg.get("index") or {}).get("embeddings") or {}
        if not emb_cfg.get("enabled", True):
            return None
        name = emb_cfg.get("model") or name
    if prefer_fake:
        fake = FakeEmbedder()
        fake.name = f"fake:{name}"
        return fake
    try:
        return BgeEmbedder(name)
    except Exception:
        return None


def probe_embedder(root: Path | None = None, disk_cfg: dict | None = None) -> tuple[object | None, str]:
    """探测嵌入器真实可用性（尝试一次轻量 encode）；返回 (embedder|None, meta 值)。"""
    emb = get_embedder(root, disk_cfg)
    if emb is None:
        return None, "disabled"
    try:
        emb.encode(["探针"])
        return emb, emb.name
    except Exception:
        return None, "disabled"


_PROBE_CACHE: dict[tuple, tuple[object | None, str]] = {}


def cached_probe(root: Path | None = None, disk_cfg: dict | None = None) -> tuple[object | None, str]:
    """进程级缓存的真实可用性探测（CLI 单次命令与常驻服务都避免重复加载模型）。"""
    key = (str(root) if root is not None else "", embed_model_name())
    if key not in _PROBE_CACHE:
        _PROBE_CACHE[key] = probe_embedder(root, disk_cfg)
    return _PROBE_CACHE[key]


def blobs_from_matrix(matrix) -> list[bytes]:
    import numpy as np

    m = np.asarray(matrix, dtype="float32")
    return [row.tobytes() for row in m]
