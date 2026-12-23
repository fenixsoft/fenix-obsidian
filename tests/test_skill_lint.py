"""SKILL.md 静态检查：frontmatter、触发描述、正文词数上限、references 齐全。"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL = REPO_ROOT / "skills" / "fenix-obsidian" / "SKILL.md"
REFS = REPO_ROOT / "skills" / "fenix-obsidian" / "references"


def _parse() -> tuple[dict, str]:
    raw = SKILL.read_text(encoding="utf-8")
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", raw, re.DOTALL)
    assert m, "SKILL.md 必须有 frontmatter"
    fm = yaml.safe_load(m.group(1))
    return fm, m.group(2)


def test_frontmatter_name_matches_dir() -> None:
    fm, _ = _parse()
    assert fm["name"] == "fenix-obsidian"
    assert fm["name"] == SKILL.parent.name


def test_description_use_when_and_limit() -> None:
    fm, _ = _parse()
    desc = fm["description"]
    assert desc.startswith("Use when"), "description 必须以 Use when 开头"
    assert len(desc) <= 1024
    # 只写触发条件：不应出现步骤性词汇
    for banned in ("Step 1", "首先", "然后执行", "步骤"):
        assert banned not in desc


def test_body_word_limit_500() -> None:
    fm, body = _parse()
    import jieba  # 与运行时同一分词器：中文按词计

    # 词口径：jieba 分词后排除纯标点/符号 token；ASCII 连续串（路径、命令）按 1 词计
    wordchar = re.compile(r"[0-9A-Za-z一-鿿]")
    cjk_words = [
        w for w in jieba.lcut(body)
        if wordchar.search(w) and not re.fullmatch(r"[0-9A-Za-z_\-\.\:/]+", w)
    ]
    ascii_words = re.findall(r"[A-Za-z0-9_\-\.\:/]+", body)
    total = len(cjk_words) + len(ascii_words)
    assert total <= 500, f"正文超限：{total} 词（CJK {len(cjk_words)} + ASCII {len(ascii_words)}）"


def test_body_required_sections() -> None:
    _, body = _parse()
    for section in ("预检", "Playbook A", "Playbook B", "写入", "硬规则", "Obsidian", "命令速查"):
        assert section in body, f"正文缺少小节：{section}"


def test_references_present_and_nonempty() -> None:
    expected = {
        "vault-conventions.md",
        "retrieval-playbook.md",
        "privacy-rules.md",
        "obsidian-markdown.md",
        "obsidian-bases.md",
    }
    files = {p.name for p in REFS.glob("*.md")}
    assert expected <= files, f"缺 references：{expected - files}"
    for name in expected:
        assert (REFS / name).stat().st_size > 100, f"{name} 疑似空文件"


def test_body_references_point_to_existing_files() -> None:
    _, body = _parse()
    for ref in re.findall(r"references/([a-z\-]+\.md)", body):
        assert (REFS / ref).is_file(), f"正文引用了不存在的 references/{ref}"
