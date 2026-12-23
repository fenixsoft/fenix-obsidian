"""旧格式 .doc / .ppt 的可选兜底：soffice 可用则转 OOXML 再抽取，否则 needs_libreoffice。"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import ExtractResult

CONVERT_TARGET = {".doc": ".docx", ".ppt": ".pptx"}


def soffice_available() -> bool:
    return shutil.which("soffice") is not None


def convert_to_ooxml(path: Path, target_ext: str, out_dir: Path) -> Path | None:
    """LibreOffice 无头转换；失败返回 None。"""
    r = subprocess.run(
        [
            "soffice", "--headless", "--convert-to", target_ext.lstrip("."),
            "--outdir", str(out_dir), str(path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    out = out_dir / (path.stem + target_ext)
    if r.returncode == 0 and out.is_file():
        return out
    return None


class LegacyExtractor:
    """构造时给出目标格式（.doc → docx 抽取器，.ppt → pptx 抽取器）。"""

    def __init__(self, source_ext: str):
        self.source_ext = source_ext.lower()
        self.target_ext = CONVERT_TARGET[self.source_ext]

    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() == self.source_ext

    def extract(self, path: Path) -> ExtractResult:
        result = ExtractResult()
        if not soffice_available():
            result.status = "needs_libreoffice"
            result.error = (
                f"{self.source_ext} 需要 LibreOffice 转换后才能抽取；"
                "安装 soffice 后重试（sudo apt install libreoffice）"
            )
            return result
        with tempfile.TemporaryDirectory(prefix="fob-legacy-") as td:
            out = convert_to_ooxml(path, self.target_ext, Path(td))
            if out is None:
                result.status = "error"
                result.error = f"LibreOffice 转换失败：{path.name}"
                return result
            if self.target_ext == ".docx":
                from . import docx as docx_mod

                inner = docx_mod.DocxExtractor().extract(out)
            else:
                from . import pptx as pptx_mod

                inner = pptx_mod.PptxExtractor().extract(out)
            return inner
