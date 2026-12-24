"""盘自动发现：.fob-disk 标记、注入挂载点列表、vault.path 各种形态。"""

from __future__ import annotations

import os
from pathlib import Path

from fob import paths


def _make_disk(base: Path, name: str = "fenix") -> Path:
    root = base / "fenix-obsidian"
    root.mkdir(parents=True)
    (root / ".fob-disk").write_text("{}", encoding="utf-8")
    (root / "vaults" / name).mkdir(parents=True)
    return root


def test_marker_hit_in_injected_mount(tmp_path: Path) -> None:
    usb = tmp_path / "fakeusb"
    usb.mkdir()
    root = _make_disk(usb)
    found = paths.find_local_root({}, mounts=[usb])
    assert found == root


def test_scan_skips_non_mount_dirs(tmp_path: Path) -> None:
    # 挂载点列表里没有该目录 → 不应发现
    usb = tmp_path / "elsewhere"
    usb.mkdir()
    _make_disk(usb)
    assert paths.find_local_root({}, mounts=[tmp_path / "nowhere"]) is None


def test_vault_path_pointing_at_root(tmp_path: Path) -> None:
    root = _make_disk(tmp_path)
    found = paths.find_local_root({"vault": {"path": str(root)}}, mounts=[])
    assert found == root


def test_vault_path_pointing_at_mount(tmp_path: Path) -> None:
    root = _make_disk(tmp_path)
    found = paths.find_local_root({"vault": {"path": str(tmp_path)}}, mounts=[])
    assert found == root


def test_vault_path_missing_marker_returns_none(tmp_path: Path) -> None:
    d = tmp_path / "plain"
    d.mkdir()
    (d / "note.md").write_text("x", encoding="utf-8")
    assert paths.find_local_root({"vault": {"path": str(d)}}, mounts=[]) is None


def test_vault_path_nonexistent_never_falls_back_to_other_disk(tmp_path: Path, monkeypatch) -> None:
    """配置了 vault.path 即钉死这块盘：路径不存在（盘被拔走）时不得静默改用
    挂载点扫描找到的另一块盘。"""
    monkeypatch.delenv("FENIX_OBSIDIAN_MOUNT_CANDIDATES", raising=False)
    other = tmp_path / "other-usb" / paths.SUBDIR
    other.mkdir(parents=True)
    (other / paths.MARKER).write_text("{}", encoding="utf-8")
    cfg = {"vault": {"path": str(tmp_path / "unplugged-usb")}}
    assert paths.find_local_root(cfg) is None


def test_mount_candidates_env_override(tmp_path: Path, monkeypatch) -> None:
    """FENIX_OBSIDIAN_MOUNT_CANDIDATES 覆盖枚举（测试密闭）；空串即不扫描任何挂载点。"""
    monkeypatch.setenv("FENIX_OBSIDIAN_MOUNT_CANDIDATES", str(tmp_path / "a") + os.pathsep + str(tmp_path / "b"))
    assert paths.default_mount_candidates() == [tmp_path / "a", tmp_path / "b"]
    monkeypatch.setenv("FENIX_OBSIDIAN_MOUNT_CANDIDATES", "")
    assert paths.default_mount_candidates() == []


def test_default_mount_candidates_shape() -> None:
    # 形态检查：返回 Path 列表，且包含 /mnt 的一级子项语义（不要求本机存在）
    cands = paths.default_mount_candidates()
    assert isinstance(cands, list)
    assert all(isinstance(p, Path) for p in cands)


def test_marker_content(tmp_path: Path) -> None:
    root = _make_disk(tmp_path, "我的库")
    (root / ".fob-disk").write_text('{"schema": 1, "vault": "我的库"}', encoding="utf-8")
    data = paths.read_marker(root)
    assert data["vault"] == "我的库"
