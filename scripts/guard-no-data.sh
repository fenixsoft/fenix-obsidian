#!/usr/bin/env bash
# guard-no-data.sh —— 防资料入库守卫（pre-commit 钩子）。
# 拒绝暂存区中出现任何资料 / 索引 / 第三方 vendor / 证书 / 私钥 / 文档二进制：
#   vaults/  index/  vendor/  *.sqlite*  *.pem  *.key  *.pdf  *.docx  *.pptx  *.xlsx
# 命中即退出非 0 并列出路径。fob/index/ 是 Python 包，不受影响（路径锚定仓库根）。
set -euo pipefail

PATTERNS='^vaults/|^index/|^vendor/|\.sqlite|\.pem$|\.key$|\.pdf$|\.docx$|\.pptx$|\.xlsx$'

if ! command -v git >/dev/null 2>&1; then
  echo "guard-no-data: git 不可用，无法检查暂存区" >&2
  exit 1
fi

files="$(git diff --cached --name-only --diff-filter=ACMR 2>/dev/null || true)"
if [ -z "$files" ]; then
  exit 0
fi

blocked="$(printf '%s\n' "$files" | grep -E -- "$PATTERNS" || true)"
if [ -n "$blocked" ]; then
  echo "guard-no-data: 暂存区包含资料 / 证书 / 二进制文档，拒绝提交。" >&2
  echo "以下文件命中守卫规则（资料永不入库，设计文档反目标 §2）：" >&2
  printf '%s\n' "$blocked" >&2
  echo "如确需提交例外，请先确认它不是个人资料；改动规则需评审 .gitignore 与本脚本。" >&2
  exit 1
fi

exit 0
