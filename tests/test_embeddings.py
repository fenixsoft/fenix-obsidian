"""嵌入层：FakeEmbedder 确定性、禁用语义、惰性加载（不装 torch 也能全绿）。"""

from __future__ import annotations

import numpy as np
import pytest

from fob.index import embeddings


def test_fake_embedder_deterministic_and_normalized() -> None:
    e = embeddings.FakeEmbedder()
    v1 = e.encode(["家庭网络 NAS"])
    v2 = e.encode(["家庭网络 NAS"])
    assert np.allclose(v1, v2)
    norm = float(np.linalg.norm(v1[0]))
    assert abs(norm - 1.0) < 1e-5
    # 不同文本向量应有区分度
    v3 = e.encode(["完全不同的内容段落"])
    assert abs(float(v1[0] @ v3[0])) < 0.9


def test_env_none_disables() -> None:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "none")
        assert embeddings.embed_model_name() == ""
        assert embeddings.get_embedder(prefer_fake=True) is None


def test_env_override_model_name() -> None:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "fake/custom")
        assert embeddings.embed_model_name() == "fake/custom"


def test_disk_config_disable(tmp_path) -> None:
    dcfg = {"index": {"embeddings": {"enabled": False, "model": "BAAI/bge-small-zh-v1.5"}}}
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FENIX_OBSIDIAN_EMBED_MODEL", "BAAI/bge-small-zh-v1.5")
        assert embeddings.get_embedder(tmp_path, dcfg, prefer_fake=True) is None


def test_blobs_roundtrip() -> None:
    e = embeddings.FakeEmbedder()
    mat = e.encode(["a", "b"])
    blobs = embeddings.blobs_from_matrix(mat)
    assert all(len(b) == e.dim * 4 for b in blobs)  # float32
    back = np.frombuffer(blobs[0], dtype="float32")
    assert np.allclose(back, mat[0])


def test_real_model_missing_degrades() -> None:
    """未安装 sentence-transformers（或模型不可用）时 probe 返回 disabled，绝不抛异常。"""
    pytest.importorskip  # noqa: B018 - 说明性占位（无用例跳过需求）
    try:
        import sentence_transformers  # noqa: F401

        return  # 真实模型可用时不测降级路径
    except ImportError:
        pass
    emb, meta = embeddings.probe_embedder(None, None)
    assert emb is None
    assert meta == "disabled"
