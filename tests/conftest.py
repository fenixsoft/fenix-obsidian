"""公共 fixtures：临时 vault、隔离 HOME。"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fixtures.make_fixtures import generate_all


@pytest.fixture()
def fixture_vault(tmp_path: Path) -> Path:
    """带完整样例资料的临时 vault 目录（未初始化盘标记）。"""
    vault = tmp_path / "vault"
    generate_all(vault)
    return vault


@pytest.fixture()
def iso_home(tmp_path: Path) -> Path:
    """隔离的 HOME 目录（配置 / 状态库落在这里，不碰真实家目录）。"""
    home = tmp_path / "home"
    home.mkdir()
    return home
