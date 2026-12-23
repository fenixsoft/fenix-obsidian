"""注册表：未知扩展 unsupported、图片/视频 not_implemented、支持类型 ok。"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fob.extract import extract_document


def _write(p: Path, content: str = "x") -> Path:
    p.write_text(content, encoding="utf-8")
    return p


def test_supported_types_ok() -> None:
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        md = _write(td_path / "a.md", "# 标题\n正文")
        html = _write(td_path / "b.html", "<html><body><p>x</p></body></html>")
        for f in (md, html):
            res = extract_document(f)
            assert res.status == "ok", f"{f} 应为 ok：{res.error}"
            assert len(res.passages) >= 1


def test_unknown_and_placeholder_types() -> None:
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        zipf = _write(td_path / "x.zip", "PK")
        jpg = _write(td_path / "y.jpg", "fake")
        res_zip = extract_document(zipf)
        res_jpg = extract_document(jpg)
        assert res_zip.status == "unsupported"
        assert res_jpg.status == "not_implemented"


def test_legacy_without_soffice_needs_libreoffice() -> None:
    import shutil

    from fob.extract import legacy

    if legacy.soffice_available():
        # 本环境装了 soffice 时跳过该降级断言
        return
    with tempfile.TemporaryDirectory() as td:
        doc = _write(Path(td) / "old.doc", "legacy")
        res = extract_document(doc)
        assert res.status == "needs_libreoffice"
        assert res.error  # 明确错误信息


def test_extractor_never_raises() -> None:
    with tempfile.TemporaryDirectory() as td:
        bad = _write(Path(td) / "broken.pdf", "not a pdf")
        res = extract_document(bad)
        assert res.status in ("error", "ok")  # 不向外抛异常即可
