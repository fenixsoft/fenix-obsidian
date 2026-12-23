"""抽取器协议与数据结构：Passage / ExtractResult / Extractor。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass
class Passage:
    """一个可索引片段：文本 + 定位 + 标题链 + 标记。

    locator 形态：
      - md/docx/html: {"para": k}；frontmatter 段为 {"frontmatter": true}
      - pdf: {"page": n}（从 1 起）；切块后追加 {"chunk": "k/n"}
      - pptx: {"slide": n}（从 1 起）
    flags：needs_ocr / needs_libreoffice 等占位标记。
    """

    text: str
    locator: dict = field(default_factory=dict)
    heading_path: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)


@dataclass
class ExtractResult:
    """单文档抽取结果：段落集合 + 文档级元数据 + 状态。"""

    passages: list[Passage] = field(default_factory=list)
    title: str = ""
    props: dict = field(default_factory=dict)
    links: list[dict] = field(default_factory=list)  # [{"target": str, "text": str}]
    status: str = "ok"  # ok | unsupported | not_implemented | needs_libreoffice | error
    error: str = ""


@runtime_checkable
class Extractor(Protocol):
    """按扩展名注册的抽取器协议。"""

    def can_handle(self, path: Path) -> bool: ...

    def extract(self, path: Path) -> ExtractResult: ...
