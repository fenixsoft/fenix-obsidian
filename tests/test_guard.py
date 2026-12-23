"""守卫脚本测试：拦截资料 / 证书 / 二进制，放行正常代码。"""

from __future__ import annotations

import subprocess
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "scripts" / "guard-no-data.sh"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True, timeout=30
    )


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "test")
    return repo


def _stage(repo: Path, rel: str, content: str = "x") -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    r = _git(repo, "add", rel)
    assert r.returncode == 0, r.stderr


def _run_guard(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(GUARD)], cwd=str(repo), capture_output=True, text=True, timeout=30
    )


def test_guard_blocks_data_files(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _stage(repo, "vaults/x/y.md", "# 笔记")
    _stage(repo, "index/fob.sqlite", "binary-ish")
    r = _run_guard(repo)
    assert r.returncode != 0
    assert "vaults/x/y.md" in r.stderr
    assert "index/fob.sqlite" in r.stderr


def test_guard_blocks_cert_and_documents(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _stage(repo, "tls/server.key")
    _stage(repo, "tls/server.pem")
    _stage(repo, "docs/report.pdf")
    _stage(repo, "docs/report.docx")
    _stage(repo, "docs/deck.pptx")
    _stage(repo, "docs/table.xlsx")
    _stage(repo, "state/server.sqlite3")
    r = _run_guard(repo)
    assert r.returncode != 0
    for name in (
        "tls/server.key",
        "tls/server.pem",
        "docs/report.pdf",
        "docs/report.docx",
        "docs/deck.pptx",
        "docs/table.xlsx",
        "state/server.sqlite3",
    ):
        assert name in r.stderr


def test_guard_allows_code(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _stage(repo, "fob/index/store.py", "STORE = 1\n")
    _stage(repo, "fob/search/fuse.py", "RRF = 60\n")
    _stage(repo, "README.md", "# fenix-obsidian\n")
    _stage(repo, "scripts/guard-no-data.sh", "#!/usr/bin/env bash\n")
    r = _run_guard(repo)
    assert r.returncode == 0, r.stderr


def test_guard_allows_empty_stage(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    r = _run_guard(repo)
    assert r.returncode == 0


def test_install_hooks_is_idempotent(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    scripts_dir = repo_root / "scripts"
    scripts_dir.mkdir(parents=True)
    subprocess.run(["cp", str(GUARD), str(scripts_dir / "guard-no-data.sh")], timeout=30)
    installer_src = (
        Path(__file__).resolve().parents[1] / "scripts" / "install-hooks.sh"
    )
    subprocess.run(["cp", str(installer_src), str(scripts_dir / "install-hooks.sh")], timeout=30)
    # 脚本与仓库同目录：安装器按自身位置推导仓库根
    _git(repo_root, "init", "-q")
    _git(repo_root, "config", "user.email", "test@example.com")
    _git(repo_root, "config", "user.name", "test")
    for _ in range(2):
        r = subprocess.run(
            ["bash", str(scripts_dir / "install-hooks.sh")],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert r.returncode == 0, r.stderr
    hook = repo_root / ".git" / "hooks" / "pre-commit"
    assert hook.exists()
    # 幂等：不重复追加
    content = hook.read_text(encoding="utf-8")
    assert content.count("guard-no-data.sh") == 1
