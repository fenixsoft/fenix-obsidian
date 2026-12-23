"""frp/apply.sh 测试：dry-run 不改文件；对副本 apply 追加且幂等；--remove 回滚。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
APPLY = REPO_ROOT / "frp" / "apply.sh"
SNIPPET = REPO_ROOT / "frp" / "frpc-remote.snippet.toml"

BASE_CONFIG = '''
serverAddr = "64.90.17.236"
serverPort = 7000

[[proxies]]
name = "ssh"
type = "tcp"
localPort = 22
remotePort = 22222
'''


def _copy_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "frpc.toml"
    cfg.write_text(BASE_CONFIG, encoding="utf-8")
    return cfg


def _run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(APPLY), "--config", str(tmp_path / "frpc.toml"), *args],
        capture_output=True, text=True, timeout=60,
        # 防呆：测试环境绝不允许真重启 —— apply.sh 的 restart 只在无 --no-restart 的 --apply 下发生
    )


def test_snippet_content_contract() -> None:
    text = SNIPPET.read_text(encoding="utf-8")
    assert 'name = "fenix-obsidian"' in text
    assert 'type = "tcp"' in text
    assert "localPort = 27123" in text
    assert "remotePort = 27123" in text
    assert 'proxyProtocolVersion = "v2"' in text
    assert "useEncryption" in text and "useCompression" in text
    assert "password" not in text.lower() and "token" not in text.lower(), "片段不得含密钥"


def test_dry_run_leaves_file_untouched(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    before = cfg.read_bytes()
    r = _run(tmp_path)
    assert r.returncode == 0, r.stderr
    assert cfg.read_bytes() == before, "dry-run 不得改配置"
    out = r.stdout
    assert "fenix-obsidian" in out, "dry-run 输出含将追加的片段"
    assert "瞬断" in out, "dry-run 输出含隧道瞬断告警"


def test_apply_appends_and_is_idempotent(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    r1 = _run(tmp_path, "--apply", "--no-restart")
    assert r1.returncode == 0, r1.stderr
    after1 = cfg.read_text(encoding="utf-8")
    assert 'name = "fenix-obsidian"' in after1
    assert "proxyProtocolVersion" in after1
    assert "ssh" in after1, "既有条目保留"
    # 幂等：再次 apply 不重复追加
    r2 = _run(tmp_path, "--apply", "--no-restart")
    assert r2.returncode == 0, r2.stderr
    after2 = cfg.read_text(encoding="utf-8")
    assert after2 == after1, "重复 apply 不得重复追加"
    assert after2.count("fenix-obsidian") == after1.count("fenix-obsidian")


def test_apply_creates_backup(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    _run(tmp_path, "--apply", "--no-restart")
    backups = list(tmp_path.glob("frpc.toml.bak-*"))
    assert backups, "apply 必须先备份配置"


def test_remove_rolls_back(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    _run(tmp_path, "--apply", "--no-restart")
    assert "fenix-obsidian" in cfg.read_text(encoding="utf-8")
    r = _run(tmp_path, "--remove")
    assert r.returncode == 0, r.stderr
    after = cfg.read_text(encoding="utf-8")
    assert "fenix-obsidian" not in after
    assert "ssh" in after, "回滚不影响既有条目"


def test_apply_on_real_repo_config_is_refused_in_tests() -> None:
    """防呆：默认配置指向 /etc/frp 时，测试绝不能真跑 --apply。"""
    # 这里只做静态断言：脚本在 config 不存在时退出非 0
    r = subprocess.run(
        ["bash", str(APPLY), "--config", "/tmp/definitely-missing-frpc.toml"],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode != 0
