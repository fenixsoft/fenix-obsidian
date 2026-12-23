"""运行时动态生成测试样例（仓库零二进制）。

用 PyMuPDF / python-docx / python-pptx 在测试运行时生成小样例：
- pdf：3 页，第 3 页无文本层（needs_ocr 场景）
- docx：1 个 Heading 1 + 正文 + 2x2 表格
- pptx：5 页，第 3 页含备注
- md / html：直接写文本
"""

from __future__ import annotations

from pathlib import Path

MD_BODY = """---
title: 家庭网络笔记
aliases:
  - 家庭网络
tags:
  - 服务器
  - 网络
date: 2026-12-23
---

# 家庭网络

## 部署

家庭服务器群晖 NAS 的管理员账号记录在 [[NAS|家里 NAS]] 笔记中，
内网地址见 [[项目/凤凰架构#部署]]。

## 备份

每晚 rsync 到备份盘，保留 14 天。
"""

HTML_BODY = """<!doctype html>
<html>
<head><title>凤凰架构部署指南</title>
<script>console.log("MUST_NOT_APPEAR")</script>
<style>body { color: red }</style>
</head>
<body>
<nav>导航栏 MUST_NOT_APPEAR</nav>
<h1>凤凰架构部署指南</h1>
<p>单体架构部署到单台服务器即可运行。</p>
<h2>微服务</h2>
<p>微服务部署需要注册中心与网关配合。</p>
<footer>页脚 MUST_NOT_APPEAR</footer>
</body>
</html>
"""


def make_pdf(path: Path) -> Path:
    import fitz

    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text((72, 100), "Home Server NAS Overview", fontsize=14)
    page1.insert_text((72, 130), "This document introduces the home NAS.")
    page2 = doc.new_page()
    page2.insert_text((72, 100), "LAN address 192.168.1.10", fontsize=12)
    page2.insert_text((72, 130), "RTX4090 workstation in the same subnet.")
    # 第 3 页：无文本层，只有图形
    page3 = doc.new_page()
    page3.draw_rect(fitz.Rect(72, 72, 300, 200))
    doc.save(str(path))
    doc.close()
    return path


def make_docx(path: Path) -> Path:
    import docx
    from docx.shared import Pt

    d = docx.Document()
    d.add_heading("部署手册", level=1)
    d.add_paragraph("将服务部署到 Ubuntu 服务器并配置 systemd 单元。")
    table = d.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "主机"
    table.cell(0, 1).text = "端口"
    table.cell(1, 0).text = "网关"
    table.cell(1, 1).text = "27123"
    d.save(str(path))
    return path


def make_pptx(path: Path) -> Path:
    from pptx import Presentation

    prs = Presentation()
    titles_bodies = [
        ("凤凰架构总览", "从单体到微服务的演进路线。"),
        ("单体架构", "单进程部署，运维简单。"),
        ("微服务架构", "按业务拆分服务，独立部署与伸缩。"),
        ("基础设施", "容器编排与服务网格。"),
        ("总结", "架构演进的取舍与权衡。"),
    ]
    for i, (title, body) in enumerate(titles_bodies, start=1):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
        if i == 3:
            slide.notes_slide.notes_text_frame.text = "备注：微服务拆分的第一原则是团队规模。"
    prs.save(str(path))
    return path


def make_md(path: Path) -> Path:
    path.write_text(MD_BODY, encoding="utf-8")
    return path


def make_html(path: Path) -> Path:
    path.write_text(HTML_BODY, encoding="utf-8")
    return path


def generate_all(vault_dir: Path) -> dict[str, Path]:
    """把全部样例写入 vault 目录的标准位置，返回 {类型: 路径}。"""
    vault_dir.mkdir(parents=True, exist_ok=True)
    refs = vault_dir / "40-References"
    notes = vault_dir / "10-Notes"
    refs.mkdir(parents=True, exist_ok=True)
    notes.mkdir(parents=True, exist_ok=True)
    return {
        "pdf": make_pdf(refs / "架构文档.pdf"),
        "docx": make_docx(refs / "部署手册.docx"),
        "pptx": make_pptx(refs / "凤凰架构.pptx"),
        "md": make_md(notes / "家庭网络.md"),
        "html": make_html(refs / "凤凰架构指南.html"),
    }


if __name__ == "__main__":
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("fixtures-out")
    for kind, p in generate_all(target).items():
        print(kind, p)
