"""增量同步：扫描 vault 与索引比对，mtime+size 变化 → 重算 sha256 → 内容变了才重抽取。

本模块先提供扫描 / 统计原语；整盘增量落库的 `sync_disk` 在索引管线中实现。
扫描跳过清单：.obsidian/、.trash/、以 . 开头的文件与目录、index/、viewer/。
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path

SKIP_DIRS = {".obsidian", ".trash", "index", "viewer"}


def relpath_of(p: Path, vault_dir: Path) -> str:
    """vault 相对路径，统一 `/` 分隔。"""
    return p.relative_to(vault_dir).as_posix()


def is_skipped(relpath: str) -> bool:
    parts = relpath.split("/")
    return any(part.startswith(".") or part in SKIP_DIRS for part in parts[:-1]) or (
        Path(relpath).name.startswith(".")
    )


def iter_vault_files(vault_dir: Path):
    """遍历 vault 下的可索引文件（已按跳过清单过滤），产出 (relpath, Path)。"""
    if not vault_dir.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(vault_dir):
        # 原地过滤目录：跳过点目录与清单目录
        dirnames[:] = [
            d for d in sorted(dirnames)
            if not d.startswith(".") and d not in SKIP_DIRS
        ]
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            p = Path(dirpath) / fn
            yield relpath_of(p, vault_dir), p


def file_state(p: Path) -> tuple[float, int]:
    st = p.stat()
    return st.st_mtime, st.st_size


def scan_changes(vault_dir: Path, conn: sqlite3.Connection) -> tuple[list[str], list[str]]:
    """对比索引与磁盘。返回 (changed_relpaths, deleted_relpaths)。

    changed = 新文件 + mtime/size 与索引不同的文件（内容是否真变由 sha256 二次确认）。
    """
    known: dict[str, tuple[float, int]] = {}
    for row in conn.execute("SELECT relpath, mtime, size FROM docs"):
        known[row["relpath"]] = (row["mtime"], row["size"])
    on_disk: set[str] = set()
    changed: list[str] = []
    for rel, p in iter_vault_files(vault_dir):
        on_disk.add(rel)
        mtime, size = file_state(p)
        if rel not in known or known[rel] != (mtime, size):
            changed.append(rel)
    deleted = sorted(set(known) - on_disk)
    return changed, deleted


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_pending(vault_dir: Path, conn: sqlite3.Connection) -> int:
    changed, deleted = scan_changes(vault_dir, conn)
    return len(changed) + len(deleted)
