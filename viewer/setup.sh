#!/usr/bin/env bash
# viewer/setup.sh —— 安装 markport 查看器到 vendor/（幂等，仓库不含任何 markport 代码与 Obsidian bundle）。
#
# 步骤：
#   ① 以固定 commit 克隆 MusiCode1/markport 到 vendor/markport（已在则 checkout 到该 commit）
#   ② 下载并处理 Obsidian 1.12.7 移动端 bundle（官方源）
#   ③ 在 src/runtime-server/server 执行 npm install --omit=dev
#
# 网络需求：GitHub 与 obsidian 下载；需经代理时导出 HTTPS_PROXY 后再运行，例如：
#   HTTPS_PROXY=http://127.0.0.1:20122 bash viewer/setup.sh
# git 走 socks5 时可另配：git config --global http.proxy socks5://127.0.0.1:20122

set -euo pipefail

MARKPORT_REPO="https://github.com/MusiCode1/markport"
# 固定 commit：升级必须走 viewer/SETUP.md 的流程，不得跟随上游漂移
MARKPORT_COMMIT="e321e7c6b7d693a4c56ae9cf2054cf8e61188988"
OBSIDIAN_VERSION="1.12.7"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
VENDOR_DIR="$REPO_ROOT/vendor"
MARKPORT_DIR="$VENDOR_DIR/markport"
BUNDLE_MARKER="$VENDOR_DIR/.obsidian-bundle-$OBSIDIAN_VERSION.done"

echo "==> 目标：$MARKPORT_DIR @ $MARKPORT_COMMIT（Obsidian $OBSIDIAN_VERSION）"

# ── ① markport 仓库（幂等）────────────────────────────────────────
if [ -d "$MARKPORT_DIR/.git" ]; then
  CURRENT_COMMIT="$(git -C "$MARKPORT_DIR" rev-parse HEAD || true)"
  if [ "$CURRENT_COMMIT" = "$MARKPORT_COMMIT" ]; then
    echo "==> markport 已在固定 commit，跳过克隆"
  else
    echo "==> 已存在克隆，checkout 到固定 commit（$CURRENT_COMMIT → $MARKPORT_COMMIT）"
    git -C "$MARKPORT_DIR" fetch --quiet origin
    git -C "$MARKPORT_DIR" checkout --quiet "$MARKPORT_COMMIT"
  fi
else
  echo "==> 克隆 markport（固定 commit）"
  git clone --quiet "$MARKPORT_REPO" "$MARKPORT_DIR"
  git -C "$MARKPORT_DIR" checkout --quiet "$MARKPORT_COMMIT"
fi

# ── ② Obsidian bundle（幂等：按版本标记跳过）──────────────────────
if [ -f "$BUNDLE_MARKER" ]; then
  echo "==> Obsidian $OBSIDIAN_VERSION bundle 已就绪，跳过下载"
else
  echo "==> 下载并处理 Obsidian 移动端 bundle（版本 $OBSIDIAN_VERSION）"
  (
    cd "$MARKPORT_DIR"
    if ! node scripts/update-obsidian-mobile.js --version "$OBSIDIAN_VERSION"; then
      echo "" >&2
      echo "错误：Obsidian bundle 下载失败。" >&2
      echo "该步骤需访问官方下载源；网络受限时请经代理重试：" >&2
      echo "  HTTPS_PROXY=http://127.0.0.1:20122 bash viewer/setup.sh" >&2
      echo "降级路径：网关的「资料库离线」页与 fob search/read 不依赖查看器，可先不部署查看器。" >&2
      exit 1
    fi
    # update-obsidian-mobile.js 内部已对 bundle 应用补丁；此处以 CLI 形态
    # 再跑一次作为显式校验（PATCHES 为空时为无操作），参数为解压出的 app.js
    node scripts/patch-obsidian-mobile.js vendor/obsidian-mobile/app.js
  )
  mkdir -p "$VENDOR_DIR"
  touch "$BUNDLE_MARKER"
fi

# bundle 落位：update 脚本产物在 markport/vendor/obsidian-mobile（仓库内部），
# 以 symlink 暴露到仓库根 vendor/obsidian-mobile（幂等；test -d 直达真身）
if [ -d "$MARKPORT_DIR/vendor/obsidian-mobile" ]; then
  ln -sfn "$MARKPORT_DIR/vendor/obsidian-mobile" "$VENDOR_DIR/obsidian-mobile"
else
  echo "错误：未发现 $MARKPORT_DIR/vendor/obsidian-mobile，bundle 处理步骤未完成。" >&2
  exit 1
fi

# ── ③ 运行时依赖（幂等）──────────────────────────────────────────
echo "==> npm install --omit=dev（src/runtime-server/server）"
(
  cd "$MARKPORT_DIR/src/runtime-server/server"
  npm install --omit=dev --no-fund --no-audit
)

if [ ! -f "$MARKPORT_DIR/src/runtime-server/server/node_modules/.package-lock.json" ] \
   && [ ! -d "$MARKPORT_DIR/src/runtime-server/server/node_modules" ]; then
  echo "错误：依赖安装后未发现 node_modules，检查 npm / Node 版本（需 Node ≥ 18）。" >&2
  exit 1
fi

cat <<'EOF'

安装完成。运行时环境变量（由 install.sh --server 生成 viewer.env，systemd 加载）：
  PORT=27125
  HOST=127.0.0.1
  VAULT_PATH=<盘>/fenix-obsidian/vaults/<name>
  VAULT_REGISTRY=<盘>/fenix-obsidian/viewer/registry.json
  WATCH_POLLING=true   # NTFS 上 inotify 不可靠，必须轮询
EOF
