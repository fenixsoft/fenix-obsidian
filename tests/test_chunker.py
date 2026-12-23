"""切块：>500 字切多块、50 字重叠、chunk 标注 k/n。"""

from __future__ import annotations

from fob.extract.chunker import chunk_passages, split_text
from fob.extract.base import Passage


def test_short_passage_untouched() -> None:
    ps = [Passage(text="短段落", locator={"page": 1})]
    out = chunk_passages(ps)
    assert len(out) == 1
    assert out[0].locator == {"page": 1}


def test_1200_chars_three_chunks_with_overlap() -> None:
    text = "".join(chr(0x4E00 + (i % 3000)) * 1 for i in range(1200))
    # 用可区分的字符：第 i 字 = str(i)[-1]，保证位置可对比
    text = "".join(str(i % 10) for i in range(1200))
    ps = [Passage(text=text, locator={"page": 2})]
    out = chunk_passages(ps)
    assert len(out) == 3
    assert [o.locator["chunk"] for o in out] == ["1/3", "2/3", "3/3"]
    assert out[0].locator["page"] == 2, "切块保留原定位"
    # 第 2 块开头 50 字 == 第 1 块结尾 50 字
    assert out[1].text[:50] == out[0].text[-50:]
    assert out[2].text[:50] == out[1].text[-50:]
    # 拼回（去重叠）应覆盖全文长度：500+450+250 = 1200
    assert len(out[0].text) + len(out[1].text[50:]) + len(out[2].text[50:]) == 1200


def test_split_text_boundaries() -> None:
    assert split_text("ab") == ["ab"]
    assert len(split_text("x" * 501)) == 2
