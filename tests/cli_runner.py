"""测试用的 CLI 子进程运行器：隔离 HOME，默认关闭向量模型。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def repo_python() -> str:
    venv_py = REPO_ROOT / ".venv" / "bin" / "python"
    return str(venv_py) if venv_py.exists() else sys.executable


def run_fob(
    args: list[str],
    home: Path,
    vault_path: Path | None = None,
    extra_env: dict[str, str] | None = None,
    timeout: int = 120,
) -> subprocess.CompletedProcess:
    """以子进程运行 `python -m fob <args>`，HOME 指向隔离目录。

    vault_path 写入机器级配置的 vault.path；为 None 时不写配置。
    返回 CompletedProcess（stdout/stderr 文本）。
    """
    env = {
        **os.environ,
        "HOME": str(home),
        "PYTHONPATH": str(REPO_ROOT),
        # 测试默认禁用向量模型：确定性、无网络、未装 torch 也可跑
        "FENIX_OBSIDIAN_EMBED_MODEL": "none",
        # 测试密闭：不扫描宿主机真实挂载点（开发机上插着已初始化的资料盘时，
        # "未配置"类用例否则会误命中真盘）；需要自动发现的用例经 extra_env 显式注入
        "FENIX_OBSIDIAN_MOUNT_CANDIDATES": "",
    }
    if extra_env:
        env.update(extra_env)
    if vault_path is not None:
        cfg_dir = home / ".config" / "fenix-obsidian"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        import yaml

        cfg_path = cfg_dir / "config.yaml"
        cfg = {}
        if cfg_path.is_file():
            try:
                cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError:
                cfg = {}
        cfg.setdefault("vault", {})["path"] = str(vault_path)
        cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return subprocess.run(
        [repo_python(), "-m", "fob", *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
        timeout=timeout,
    )
