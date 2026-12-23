"""三级配置：

- 机器级 ~/.config/fenix-obsidian/config.yaml（0600）：vault.path、remote.url/token/pin、mode
- 盘级   <盘>/fenix-obsidian/fob.yaml：vault 名与索引设置
- 服务器级 ~/.config/fenix-obsidian/server.yaml（0600）：API/网关/查看器、tls、备份、state_db
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import yaml

APP_DIR = "fenix-obsidian"

DEFAULT_DISK_CONFIG: dict = {
    "vault": "",
    "index": {
        "chunk_chars": 500,
        "overlap": 50,
        "embeddings": {"enabled": True, "model": "BAAI/bge-small-zh-v1.5"},
    },
}


def config_home() -> Path:
    """机器级配置目录（可被 FENIX_OBSIDIAN_CONFIG_DIR 覆盖，便于测试与多实例）。"""
    env = os.environ.get("FENIX_OBSIDIAN_CONFIG_DIR")
    if env:
        return Path(env)
    return Path.home() / ".config" / APP_DIR


def data_home() -> Path:
    """服务器本地状态目录（tokens / 会话 / 审计），不放 USB 盘。"""
    env = os.environ.get("FENIX_OBSIDIAN_DATA_DIR")
    if env:
        return Path(env)
    return Path.home() / ".local" / "share" / APP_DIR


def machine_path() -> Path:
    return config_home() / "config.yaml"


def server_path() -> Path:
    return config_home() / "server.yaml"


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return {}
    return data if isinstance(data, dict) else {}


def _write_private(path: Path, text: str) -> None:
    """写文件并强制 0600（目录 0700）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.parent.chmod(0o700)
    except OSError:
        pass
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        path.chmod(0o600)
    except OSError:
        pass


# ── 机器级 ──────────────────────────────────────────────────────────
def load_machine() -> dict:
    return _read_yaml(machine_path())


def save_machine(cfg: dict) -> Path:
    p = machine_path()
    _write_private(p, yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    return p


def set_remote(url: str, token: str, pin: str | None = None) -> Path:
    cfg = load_machine()
    remote = cfg.setdefault("remote", {})
    remote["url"] = url
    remote["token"] = token
    if pin:
        remote["pin"] = pin
    return save_machine(cfg)


# ── 盘级 ────────────────────────────────────────────────────────────
def disk_config_path(root: Path) -> Path:
    return root / "fob.yaml"


def load_disk(root: Path) -> dict:
    cfg = dict(DEFAULT_DISK_CONFIG)
    cfg.update(_read_yaml(disk_config_path(root)))
    return cfg


def save_disk(root: Path, cfg: dict) -> Path:
    p = disk_config_path(root)
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


# ── 服务器级 ────────────────────────────────────────────────────────
def load_server() -> dict:
    return _read_yaml(server_path())


def save_server(cfg: dict) -> Path:
    p = server_path()
    _write_private(p, yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    return p


# ── 展示 ────────────────────────────────────────────────────────────
def mask_token(token: str | None) -> str:
    """掩码显示：只保留前 4 个字符，其余以 … 代替（真实 token 长度下 ≥60% 被掩码）。"""
    if not token:
        return ""
    return token[:4] + "…"


def machine_for_display(cfg: dict) -> dict:
    out = {
        "config_path": str(machine_path()),
        "mode": cfg.get("mode", "auto"),
        "vault": {"path": (cfg.get("vault") or {}).get("path")},
        "remote": {
            "url": (cfg.get("remote") or {}).get("url"),
            "token": mask_token((cfg.get("remote") or {}).get("token")),
            "pin": (cfg.get("remote") or {}).get("pin"),
        },
    }
    return out


def fix_file_mode(path: Path) -> None:
    """把凭据类文件权限收敛到 0600（幂等）。"""
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode != 0o600:
            path.chmod(0o600)
    except OSError:
        pass
