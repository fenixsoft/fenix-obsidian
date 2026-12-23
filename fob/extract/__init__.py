"""按扩展名注册的抽取器表；未知扩展 → unsupported，图片 / 视频 → not_implemented。

MUST NOT 中断整次索引：抽取失败以 ExtractResult.status 表达。
"""

from __future__ import annotations

from pathlib import Path

from .base import ExtractResult, Extractor, Passage
from .chunker import chunk_passages
from .docx import DocxExtractor
from .html import HtmlExtractor
from .legacy import LegacyExtractor
from .markdown import MarkdownExtractor
from .pdf import PdfExtractor
from .pptx import PptxExtractor

# 已支持：按扩展名注册
REGISTRY: dict[str, type] = {
    ".md": MarkdownExtractor,
    ".pdf": PdfExtractor,
    ".docx": DocxExtractor,
    ".pptx": PptxExtractor,
    ".html": HtmlExtractor,
    ".htm": HtmlExtractor,
    ".doc": lambda: LegacyExtractor(".doc"),
    ".ppt": lambda: LegacyExtractor(".ppt"),
}

# 已知但 v1 不实现（预留接口）：状态 not_implemented，不中断索引
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".svg", ".bmp", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
NOT_IMPLEMENTED_EXTS = IMAGE_EXTS | VIDEO_EXTS


def get_extractor(path: Path):
    """返回扩展名对应的抽取器实例；未知扩展返回 None。"""
    entry = REGISTRY.get(path.suffix.lower())
    if entry is None:
        return None
    return entry()


def extract_document(path: Path) -> ExtractResult:
    """按扩展名分派抽取。未知扩展与图片 / 视频返回对应状态的结果（零段落）。"""
    ext = path.suffix.lower()
    if ext in NOT_IMPLEMENTED_EXTS:
        return ExtractResult(
            title=path.stem,
            status="not_implemented",
            error="图片 / 视频抽取为预留接口，v1 未实现",
        )
    extractor = get_extractor(path)
    if extractor is None:
        return ExtractResult(
            title=path.stem,
            status="unsupported",
            error=f"未注册的扩展名：{ext}",
        )
    try:
        return extractor.extract(path)
    except Exception as e:  # 抽取器内部未捕获异常：记 error，索引继续
        return ExtractResult(title=path.stem, status="error", error=str(e))


def indexable(ext: str) -> bool:
    """该扩展名是否会产生可检索内容。"""
    return ext.lower() in REGISTRY


__all__ = [
    "ExtractResult",
    "Extractor",
    "Passage",
    "chunk_passages",
    "extract_document",
    "get_extractor",
    "indexable",
    "REGISTRY",
]
