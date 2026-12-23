"""`fob init`：盘级布局初始化（--disk）与服务器证书 / 配置初始化（--server）。全部幂等。"""

from __future__ import annotations

import json
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import config, tls

DISK_SCHEMA = 1


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def template_dir() -> Path:
    """仓库内 vault-template 目录。"""
    return Path(__file__).resolve().parents[1] / "vault-template"


def _copy_tree_skip_existing(src: Path, dst: Path) -> list[str]:
    """复制目录树到 dst，已存在的文件与目录一律跳过（绝不覆盖资料）。返回新建的相对路径。"""
    created: list[str] = []
    dst.mkdir(parents=True, exist_ok=True)
    for item in sorted(src.iterdir()):
        target = dst / item.name
        if item.is_dir():
            created.extend(_copy_tree_skip_existing(item, target))
        else:
            if target.exists():
                continue
            shutil.copy2(item, target)
            created.append(str(target.relative_to(dst)))
    return created


def init_disk(mount: Path, name: str, template: Path | None = None) -> dict:
    """在 <mount>/fenix-obsidian/ 下建盘级布局；幂等，不覆盖任何已有文件。

    布局：.fob-disk、fob.yaml、vaults/<name>/（模板骨架）、index/fob.sqlite、viewer/。
    """
    from .index import store

    root = mount / "fenix-obsidian"
    root.mkdir(parents=True, exist_ok=True)
    (root / "viewer").mkdir(parents=True, exist_ok=True)

    # .fob-disk 盘标记
    marker = root / ".fob-disk"
    if not marker.is_file():
        marker.write_text(
            json.dumps({"schema": DISK_SCHEMA, "created": _utc_now(), "vault": name}, ensure_ascii=False),
            encoding="utf-8",
        )

    # 盘级配置
    fob_yaml = root / "fob.yaml"
    if not fob_yaml.is_file():
        cfg = dict(config.DEFAULT_DISK_CONFIG)
        cfg["vault"] = name
        fob_yaml.write_text(
            yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )

    # vault 骨架（从模板复制，已存在的一律跳过）
    src = template if template is not None else template_dir()
    created: list[str] = []
    vault_dir = root / "vaults" / name
    if src.is_dir():
        created = _copy_tree_skip_existing(src, vault_dir)

    # 空索引（schema 已建）；已存在则保持不动
    db_path = root / "index" / "fob.sqlite"
    if not db_path.is_file():
        conn = store.create_db(db_path)
        store.set_meta(conn, "schema", str(DISK_SCHEMA))
        conn.commit()
        conn.close()

    return {"ok": True, "root": str(root), "vault": name, "created": created}


def init_server(config_dir: Path | None = None) -> dict:
    """服务器初始化：自签证书（4 SAN）+ internal_secret + server.yaml（已存在跳过）。

    返回含 SHA-256 指纹，供客户端 `fob config set remote --pin` 固定。
    """
    home = config_dir if config_dir is not None else config.config_home()
    tls_info = tls.generate_self_signed(home / "tls")

    server_yaml = home / "server.yaml"
    created_yaml = False
    if not server_yaml.is_file():
        from_path = Path(__file__).resolve().parents[1] / "config" / "server.yaml.template"
        text = from_path.read_text(encoding="utf-8") if from_path.is_file() else ""
        server_yaml.write_text(text, encoding="utf-8")
        server_yaml.chmod(0o600)
        created_yaml = True

    cfg = config._read_yaml(server_yaml) if server_yaml.is_file() else {}
    secret_file = home / "internal_secret"
    created_secret = False
    internal_secret = cfg.get("internal_secret", "")
    if not internal_secret and secret_file.is_file():
        internal_secret = secret_file.read_text(encoding="utf-8").strip()
    if not internal_secret:
        internal_secret = secrets.token_urlsafe(32)
        secret_file.write_text(internal_secret, encoding="utf-8")
        secret_file.chmod(0o600)
        created_secret = True
    if not cfg.get("internal_secret"):
        cfg["internal_secret"] = internal_secret
        config.save_server(cfg)

    return {
        "ok": True,
        "cert": tls_info["cert"],
        "key": tls_info["key"],
        "fingerprint": tls_info["fingerprint"],
        "server_yaml": str(server_yaml),
        "created": {
            "tls": tls_info["created"],
            "server_yaml": created_yaml,
            "internal_secret": created_secret,
        },
    }
