"""分词器：两字中文词、IP、大小写归一；索引与查询同源。"""

from __future__ import annotations

from fob.index import tokenize


def test_two_char_chinese_word() -> None:
    # 「管理员账号」须切出「账号」（FTS5 trigram 做不到的两字词由此覆盖）
    tokens = tokenize.tokenize("管理员账号是什么").split(" ")
    assert "账号" in tokens
    assert "管理员" in tokens


def test_ascii_lowercase() -> None:
    tokens = tokenize.tokenize("RTX4090 GPU NAS").split(" ")
    assert "rtx4090" in tokens
    assert "gpu" in tokens
    assert "nas" in tokens
    assert "RTX4090" not in tokens


def test_ip_fragments() -> None:
    # jieba 对 IP 会碎片化；词法索引只要稳定即可（子串检索由 fts_tri 承担）
    tokens = tokenize.tokenize("192.168.1.10").split(" ")
    assert "192.168" in tokens or "1.10" in tokens


def test_query_terms_same_tokenizer() -> None:
    # 索引与查询同源：同文本的词元完全一致
    text = "家庭网络 备份策略"
    assert tokenize.tokenize(text) == " ".join(tokenize.query_terms(text))


def test_match_query_and_or() -> None:
    m = tokenize.match_query("NAS IP")
    assert '"nas"' in m and '"ip"' in m and " OR " not in m
    o = tokenize.match_query("NAS IP", operator="OR")
    assert " OR " in o


def test_empty_and_edge() -> None:
    assert tokenize.tokenize("") == ""
    assert tokenize.query_terms("   ") == []
    assert tokenize.match_query("") == ""
