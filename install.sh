#!/usr/bin/env bash
# install.sh —— fenix-obsidian 安装器（幂等）。
#
# harness 模式（默认）：
#   python3 ≥ 3.10 检查 → .venv + pip install → bin/fob 软链到 ~/.local/bin
#   → skill 软链到 ~/.agents/skills 与 ~/.claude/skills → 末尾 fob status
# 服务器模式：bash install.sh --server [--start] [--dry-run]
#
# 幂等：已安装的依赖 / 软链 / 配置一律跳过；绝不覆盖人工改动。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$SCRIPT_DIR"
CONFIG_DIR="${HOME}/.config/fenix-obsidian"
LOCAL_BIN="${HOME}/.local/bin"

SERVER_MODE=0
SERVER_START=0
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --server) SERVER_MODE=1 ;;
    --start) SERVER_START=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help) grep '^#' "$0" | head -12; exit 0 ;;
    *) echo "未知参数：$arg" >&2; exit 2 ;;
  esac
done

info() { echo "==> $*"; }
warn() { echo "!! $*" >&2; }
dry() {
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

# ── python 与依赖 ──────────────────────────────────────────────────
info "检查 python3 ≥ 3.10"
if ! command -v python3 >/dev/null 2>&1; then
  warn "python3 不可用：请安装 Python ≥ 3.10"; exit 1
fi
PYVER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
python3 - "$PYVER" <<'EOF' || { warn "需要 Python ≥ 3.10，当前 $1"; exit 1; }
import sys
sys.exit(0 if tuple(int(x) for x in sys.argv[1].split(".")) >= (3, 10) else 1)
EOF
echo "python3 $PYVER OK"

if [ ! -x "$REPO_ROOT/.venv/bin/python" ]; then
  info "创建 .venv"
  dry python3 -m venv "$REPO_ROOT/.venv"
else
  echo ".venv 已存在，跳过创建"
fi

DEPS_MARKER="$REPO_ROOT/.venv/.fob-deps-ok"
if [ -f "$DEPS_MARKER" ]; then
  info "依赖已安装（标记 $DEPS_MARKER），跳过 pip install"
else
  info "pip install -r requirements.txt"
  dry "$REPO_ROOT/.venv/bin/pip" install -q -r "$REPO_ROOT/requirements.txt"
  [ "$DRY_RUN" = "1" ] || touch "$DEPS_MARKER"
fi

# ── fob 启动器 ─────────────────────────────────────────────────────
info "软链 bin/fob → $LOCAL_BIN/fob"
mkdir -p "$LOCAL_BIN"
if [ -e "$LOCAL_BIN/fob" ] && [ "$(readlink -f "$LOCAL_BIN/fob" 2>/dev/null)" = "$REPO_ROOT/bin/fob" ]; then
  echo "fob 启动器已安装，跳过"
else
  dry ln -sfn "$REPO_ROOT/bin/fob" "$LOCAL_BIN/fob"
fi
case ":$PATH:" in
  *":$LOCAL_BIN:"*) ;;
  *) warn "$LOCAL_BIN 不在 PATH 中；请将其加入 PATH 后 fob 才能直接调用" ;;
esac

# ── skill 软链（真身在仓库，pull 即全 harness 更新）─────────────────
install_skill_link() {
  local dest_dir="$1" dest="$1/fenix-obsidian" src="$REPO_ROOT/skills/fenix-obsidian"
  mkdir -p "$dest_dir"
  if [ -L "$dest" ]; then
    if [ "$(readlink -f "$dest")" = "$src" ]; then
      echo "skill 已安装：$dest"
    else
      warn "$dest 指向 $(readlink -f "$dest")，非本仓库；按约定不覆盖，请人工处理"
    fi
  elif [ -e "$dest" ]; then
    warn "$dest 已存在且不是软链；按约定不覆盖，请人工处理"
  else
    dry ln -s "$src" "$dest"
    [ "$DRY_RUN" = "1" ] || echo "已安装 skill 软链：$dest"
  fi
}
install_skill_link "${HOME}/.agents/skills"
install_skill_link "${HOME}/.claude/skills"

# ── 服务器模式 ─────────────────────────────────────────────────────
if [ "$SERVER_MODE" = "1" ]; then
  info "服务器模式：查看器 / 证书 / systemd"
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] bash $REPO_ROOT/viewer/setup.sh"
    echo "[dry-run] 生成 $CONFIG_DIR/server.yaml（已存在则跳过）"
    echo "[dry-run] fob init --server（自签证书 + internal_secret，输出指纹）"
    echo "[dry-run] 生成 $CONFIG_DIR/viewer.env（PORT=27125 HOST=127.0.0.1 WATCH_POLLING=true…）"
    echo "[dry-run] 安装 systemd 用户单元到 ${HOME}/.config/systemd/user/"
    echo "[dry-run] fenix-obsidian-api.service / fenix-obsidian-viewer.service / fenix-obsidian-gateway.service"
    echo "[dry-run] fenix-obsidian-snapshot.service + fenix-obsidian-snapshot.timer"
    [ "$SERVER_START" = "1" ] && echo "[dry-run] systemctl --user daemon-reload && systemctl --user enable --now fenix-obsidian-api fenix-obsidian-viewer fenix-obsidian-gateway fenix-obsidian-snapshot.timer"
  else
    info "运行 viewer/setup.sh（markport 固定 commit + Obsidian bundle）"
    bash "$REPO_ROOT/viewer/setup.sh"

    if [ ! -f "$CONFIG_DIR/server.yaml" ]; then
      info "生成 server.yaml（模板）"
      mkdir -p "$CONFIG_DIR"
      cp "$REPO_ROOT/config/server.yaml.template" "$CONFIG_DIR/server.yaml"
      chmod 600 "$CONFIG_DIR/server.yaml"
    else
      echo "server.yaml 已存在，跳过（不覆盖人工改动）"
    fi

    info "fob init --server（证书 / secret / 指纹）"
    "$REPO_ROOT/bin/fob" init --server || warn "fob init --server 失败（缺 openssl？），稍后手动执行"

    # viewer.env 的 VAULT_PATH 必须指向资料盘上的 vault。盘根经 `fob status` 解析——
    # 与 CLI 同一发现逻辑（vault.path 配置 + 挂载点扫描），不在这里另写一份半套判定
    # （曾只认 vault.path，README 快速开始「init --disk 后不写配置」必然落空）。
    # 未发现盘时写占位符并明确告警；带占位符的文件不算人工改动，下次运行自动重生成。
    REGEN_VIEWER_ENV=1
    if [ -f "$CONFIG_DIR/viewer.env" ] && ! grep -q '<盘>' "$CONFIG_DIR/viewer.env"; then
      echo "viewer.env 已存在，跳过"
      REGEN_VIEWER_ENV=0
    fi
    if [ "$REGEN_VIEWER_ENV" = "1" ]; then
      info "生成 viewer.env"
      ROOT_DIR="$("$REPO_ROOT/bin/fob" status 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin).get("root") or "")' 2>/dev/null || true)"
      VAULT_NAME="fenix"
      if [ -n "$ROOT_DIR" ]; then
        VAULT_NAME="$(python3 -c "import json;print(json.load(open('$ROOT_DIR/.fob-disk'))['vault'])" 2>/dev/null || echo fenix)"
      else
        warn "未发现资料盘：viewer.env 暂用占位符 <盘>；fob init --disk 后重新执行 bash install.sh --server 即自动修正"
      fi
      mkdir -p "$CONFIG_DIR"
      cat > "$CONFIG_DIR/viewer.env" <<EOF
PORT=27125
HOST=127.0.0.1
VAULT_PATH=${ROOT_DIR:-<盘>/fenix-obsidian}/vaults/${VAULT_NAME}
VAULT_REGISTRY=${ROOT_DIR:-<盘>/fenix-obsidian}/viewer/registry.json
WATCH_POLLING=true
EOF
      chmod 600 "$CONFIG_DIR/viewer.env"
    fi

    info "安装 systemd 用户单元"
    SYSTEMD_DIR="${HOME}/.config/systemd/user"
    mkdir -p "$SYSTEMD_DIR"
    for unit in fenix-obsidian-api.service fenix-obsidian-viewer.service fenix-obsidian-gateway.service fenix-obsidian-snapshot.service fenix-obsidian-snapshot.timer; do
      sed "s|__REPO_ROOT__|$REPO_ROOT|g" "$REPO_ROOT/systemd/$unit" > "$SYSTEMD_DIR/$unit"
      echo "已安装：$SYSTEMD_DIR/$unit"
    done

    if [ "$SERVER_START" = "1" ]; then
      info "systemctl --user daemon-reload && enable --now"
      systemctl --user daemon-reload
      systemctl --user enable --now fenix-obsidian-api.service fenix-obsidian-viewer.service fenix-obsidian-gateway.service fenix-obsidian-snapshot.timer
      # 向 markport 登记资料盘上的 vault：markport 只在 /api/vaults/open 时写
      # registry.json，没有「启动即注册 VAULT_PATH」的逻辑。不登记则浏览器首开落在
      # Obsidian 引导页、无 vault 可选，fob open 深链也只能回退到 vault 名。
      # 幂等：同一路径返回同一 id。viewer.env 仍是 <盘> 占位符（无盘）时跳过。
      VAULT_PATH_ENV="$(sed -n 's/^VAULT_PATH=//p' "$CONFIG_DIR/viewer.env" 2>/dev/null || true)"
      VIEWER_PORT_ENV="$(sed -n 's/^PORT=//p' "$CONFIG_DIR/viewer.env" 2>/dev/null || echo 27125)"
      if [ -n "$VAULT_PATH_ENV" ] && ! printf '%s' "$VAULT_PATH_ENV" | grep -q '<盘>'; then
        for _ in $(seq 1 30); do
          curl -s -o /dev/null "http://127.0.0.1:${VIEWER_PORT_ENV:-27125}/" && break
          sleep 0.5
        done
        REG_PAYLOAD="$(python3 -c 'import json,sys; print(json.dumps({"path": sys.argv[1], "create": False}))' "$VAULT_PATH_ENV")"
        info "向查看器登记 vault（markport /api/vaults/open）"
        curl -s -X POST "http://127.0.0.1:${VIEWER_PORT_ENV:-27125}/api/vaults/open" \
          -H 'Content-Type: application/json' -d "$REG_PAYLOAD" || warn "查看器未就绪，vault 未登记：稍后重跑 bash install.sh --server --start"
        echo
      fi
    else
      cat <<'EOF'

下一步（人工确认后执行）：
  1. 插入 USB 资料盘并初始化：  fob init --disk /mnt/usb-1tb --name fenix
  2. 签发设备 token：           fob token create --name 服务器 --scopes search,read
  3. 启动服务：                 bash install.sh --server --start
  4. frp 预演后人工应用：       bash frp/apply.sh   # 默认 dry-run
  5. 端到端探测：               curl -k https://127.0.0.1:27123/healthz
EOF
    fi
  fi
fi

# ── 末尾状态（不影响安装退出码）────────────────────────────────────
info "fob status"
if [ "$DRY_RUN" = "1" ]; then
  echo "[dry-run] fob status"
else
  if "$LOCAL_BIN/fob" status --text 2>/dev/null || "$REPO_ROOT/bin/fob" status --text 2>/dev/null; then
    :
  else
    warn "fob status 报不可用属正常（尚未配置盘 / 远端）；按上方提示配置即可"
  fi
fi
info "安装完成。"
exit 0
