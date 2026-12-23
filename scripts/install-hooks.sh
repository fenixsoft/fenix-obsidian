#!/usr/bin/env bash
# install-hooks.sh —— 把 guard-no-data.sh 安装为本仓库的 pre-commit 钩子（幂等）。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

# 用 git 自己解析 hooks 目录（兼容普通仓库与 git worktree）
hooks_dir="$(cd "$REPO_ROOT" && git rev-parse --git-path hooks)"
case "$hooks_dir" in
  /*) ;;                      # 绝对路径（worktree 等场景）
  *) hooks_dir="$REPO_ROOT/$hooks_dir" ;;
esac
HOOK="$hooks_dir/pre-commit"

mkdir -p "$hooks_dir"

marker="# fenix-obsidian guard-no-data"
if [ -f "$HOOK" ] && grep -qF "$marker" "$HOOK"; then
  echo "pre-commit 钩子已安装，跳过。"
else
  if [ -f "$HOOK" ]; then
    echo "已存在其他 pre-commit 钩子，追加守卫调用（保留原逻辑）。" >&2
  fi
  cat >>"$HOOK" <<EOF
$marker
"$SCRIPT_DIR/guard-no-data.sh"
EOF
  echo "已安装 pre-commit 钩子：$HOOK"
fi

chmod +x "$HOOK" "$SCRIPT_DIR/guard-no-data.sh"
echo "完成。"
