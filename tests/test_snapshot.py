"""快照：rsync 落位、两次执行、keep_days 轮换、盘离线报错。"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from fob.errors import FobError
from fob.snapshot import prune_old_snapshots, take_snapshot


@pytest.fixture()
def disk_and_backup(tmp_path: Path, monkeypatch):
    from fob.init import init_disk
    from fob.index import store, sync

    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    vault = root / "vaults" / "fenix"
    (vault / "10-Notes").mkdir(parents=True, exist_ok=True)
    (vault / "10-Notes" / "n.md").write_text("内容\n", encoding="utf-8")
    conn = store.create_db(root / "index" / "fob.sqlite")
    sync.sync_disk(root, conn)
    conn.close()

    backup_dir = tmp_path / "backup"
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "server.yaml").write_text(
        yaml.safe_dump({"backup": {"dir": str(backup_dir), "keep_days": 14}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(cfg_dir))
    return root, backup_dir


def test_snapshot_creates_daily_dir(disk_and_backup) -> None:
    root, backup_dir = disk_and_backup
    res = take_snapshot(root)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    assert res["ok"] is True
    assert (backup_dir / today / ".fob-disk").is_file()
    assert (backup_dir / today / "vaults" / "fenix" / "10-Notes" / "n.md").is_file()
    # 索引也随盘快照
    assert (backup_dir / today / "index" / "fob.sqlite").is_file()


def test_snapshot_twice_and_rotation(disk_and_backup) -> None:
    root, backup_dir = disk_and_backup
    take_snapshot(root)
    time.sleep(0.1)
    take_snapshot(root)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    assert (backup_dir / today).is_dir()

    # 伪造 30 天前的旧快照 → 超过 keep_days=14 被删
    old = backup_dir / "2026-01-01"
    old.mkdir()
    (old / "x.txt").write_text("old", encoding="utf-8")
    old_time = (datetime.now(timezone.utc) - timedelta(days=30)).timestamp()
    os.utime(old, (old_time, old_time))
    res = take_snapshot(root)
    assert "2026-01-01" in res["pruned"], "旧快照必须被清理"
    assert not old.exists()
    assert (backup_dir / today).is_dir(), "当日快照保留"


def test_prune_keeps_recent(disk_and_backup) -> None:
    _, backup_dir = disk_and_backup
    backup_dir.mkdir(parents=True, exist_ok=True)
    recent = backup_dir / "2026-12-20"
    recent.mkdir()
    old_time = (datetime.now(timezone.utc) - timedelta(days=3)).timestamp()
    os.utime(recent, (old_time, old_time))
    removed = prune_old_snapshots(backup_dir, keep_days=14)
    assert removed == []
    assert recent.exists()


def test_snapshot_offline_disk_errors(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "server.yaml").write_text(
        yaml.safe_dump({"backup": {"dir": str(tmp_path / "b"), "keep_days": 14}}), encoding="utf-8"
    )
    (cfg_dir / "config.yaml").write_text(
        yaml.safe_dump({"vault": {"path": str(tmp_path / "nope")}}), encoding="utf-8"
    )
    monkeypatch.setenv("FENIX_OBSIDIAN_CONFIG_DIR", str(cfg_dir))
    with pytest.raises(FobError) as ei:
        take_snapshot()
    assert ei.value.code == "disk_offline"


def test_cli_snapshot(iso_home, tmp_path: Path) -> None:
    from tests.cli_runner import run_fob

    from fob.init import init_disk
    from fob.index import store, sync

    mount = tmp_path / "usb"
    mount.mkdir()
    root = Path(init_disk(mount, "fenix")["root"])
    conn = store.create_db(root / "index" / "fob.sqlite")
    sync.sync_disk(root, conn)
    conn.close()
    backup_dir = tmp_path / "backup"
    cfg_dir = iso_home / ".config" / "fenix-obsidian"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "server.yaml").write_text(
        yaml.safe_dump({"backup": {"dir": str(backup_dir), "keep_days": 14}}), encoding="utf-8"
    )
    r = run_fob(["snapshot"], home=iso_home, vault_path=mount)
    assert r.returncode == 0, r.stderr + r.stdout
    import json

    data = json.loads(r.stdout)
    assert data["ok"] is True
    assert (backup_dir / data["dest"]).is_dir() or Path(data["dest"]).is_dir()
