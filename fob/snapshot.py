"""每日快照：rsync <盘>/fenix-obsidian/ → backup.dir/YYYY-MM-DD/，保留 keep_days 天。"""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import load_server
from .errors import FobError


def _backup_dir() -> Path:
    scfg = load_server()
    return Path(str((scfg.get("backup") or {}).get("dir", "/backup/fenix-obsidian/snapshots"))).expanduser()


def _keep_days() -> int:
    scfg = load_server()
    return int((scfg.get("backup") or {}).get("keep_days", 14))


def find_disk_root_from_config() -> Path | None:
    from . import config, paths

    cfg = config.load_machine()
    return paths.find_local_root(cfg)


def take_snapshot(root: Path | None = None) -> dict:
    """执行一次快照。root 缺省时从配置自动发现。盘离线报 disk_offline。"""
    if root is None:
        root = find_disk_root_from_config()
    if root is None or not (root / ".fob-disk").is_file():
        raise FobError(
            "disk_offline",
            "资料盘离线，无法快照",
            "插入 USB 资料盘后重试",
        )
    dest_parent = _backup_dir()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    dest = dest_parent / day
    dest_parent.mkdir(parents=True, exist_ok=True)

    if shutil.which("rsync") is None:
        raise FobError("snapshot_failed", "rsync 不可用", "安装 rsync：sudo apt install rsync")
    r = subprocess.run(
        [
            "rsync", "-a", "--delete",
            "--exclude", "viewer/registry.json.lock",
            str(root) + "/",
            str(dest) + "/",
        ],
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if r.returncode != 0:
        raise FobError("snapshot_failed", f"rsync 失败：{r.stderr.strip()[:200]}", "检查备份盘挂载与空间")
    removed = prune_old_snapshots(dest_parent, keep_days=_keep_days())
    return {
        "ok": True,
        "source": str(root),
        "dest": str(dest),
        "pruned": removed,
    }


def prune_old_snapshots(dest_parent: Path, keep_days: int, now: datetime | None = None) -> list[str]:
    """删除超过 keep_days 的快照目录（按目录 mtime）。"""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=keep_days)
    removed: list[str] = []
    if not dest_parent.is_dir():
        return removed
    for p in sorted(dest_parent.iterdir()):
        if not p.is_dir():
            continue
        try:
            mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
        except OSError:
            continue
        if mtime < cutoff:
            shutil.rmtree(p, ignore_errors=True)
            removed.append(p.name)
    return removed
