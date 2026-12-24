"""跨平台盘自动发现：通过 <挂载点>/fenix-obsidian/.fob-disk 标记定位资料盘根目录。"""

from __future__ import annotations

import os
import string
from pathlib import Path

MARKER = ".fob-disk"
SUBDIR = "fenix-obsidian"
MOUNT_CANDIDATES_ENV = "FENIX_OBSIDIAN_MOUNT_CANDIDATES"


def _listdir_safe(d: Path) -> list[Path]:
    try:
        return sorted(p for p in d.iterdir())
    except OSError:
        return []


def default_mount_candidates() -> list[Path]:
    """按固定层级枚举可能的挂载点：/mnt/*、/media/*/*、/run/media/*/*、/Volumes/*、Windows 盘符。

    环境变量 FENIX_OBSIDIAN_MOUNT_CANDIDATES（os.pathsep 分隔）可覆盖枚举结果，便于测试与
    多实例隔离；设为空串即不扫描任何挂载点。未设置时按固定层级枚举。
    """
    env = os.environ.get(MOUNT_CANDIDATES_ENV)
    if env is not None:
        return [Path(p) for p in env.split(os.pathsep) if p]
    out: list[Path] = []
    for base, depth in ((Path("/mnt"), 1), (Path("/media"), 2), (Path("/run/media"), 2)):
        for level1 in _listdir_safe(base):
            out.append(level1)
            if depth >= 2:
                out.extend(_listdir_safe(level1))
    out.extend(_listdir_safe(Path("/Volumes")))
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:/")
            if drive.exists():
                out.append(drive)
    return out


def is_disk_root(p: Path) -> bool:
    return (p / MARKER).is_file()


def find_local_root(cfg: dict, mounts: list[Path] | None = None) -> Path | None:
    """本地盘根目录判定：① 配置 vault.path；② 默认挂载点扫描。

    vault.path 可指向挂载点（…/usb-1tb）或直接指向 fenix-obsidian 根目录。
    未命中返回 None。mounts 可注入供测试。
    """
    vp = (cfg.get("vault") or {}).get("path")
    if vp:
        p = Path(vp).expanduser()
        if is_disk_root(p):
            return p
        if p.name == SUBDIR and (p.parent / MARKER).is_file():
            return p
        if is_disk_root(p / SUBDIR):
            return p / SUBDIR
        # 配置了路径但未命中（标记缺失或路径不存在）：视为盘未插入，返回 None（status
        # 会给出应插入位置）。MUST NOT 回退到挂载点扫描——配置即钉死这块盘，否则盘
        # 拔走时会静默改用扫描到的另一块盘。
        return None
    for m in (mounts if mounts is not None else default_mount_candidates()):
        cand = m / SUBDIR
        if is_disk_root(cand):
            return cand
    return None


def read_marker(root: Path) -> dict:
    """读取 .fob-disk 标记内容（损坏时返回空 dict）。"""
    import json

    try:
        return json.loads((root / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
