#!/usr/bin/env bash
# frp/apply.sh —— 把 frpc-remote.snippet.toml 追加进 frpc 配置（默认 dry-run）。
#
# 用法：
#   bash frp/apply.sh [--config /etc/frp/frpc-remote.toml] [--apply] [--no-restart] [--remove]
#
# 默认 dry-run：打印将追加的 diff 与「重启将瞬断所有隧道」告警，不改任何文件。
# --apply：备份配置 → 若片段缺失则追加 → systemctl restart frpc@remote（--no-restart 跳过）
#          → 探测既有隧道（3080 / 8787 / 22222）与新隧道 /healthz，逐条打印结果。
# --remove：回滚（删除本脚本追加的片段块，同样先备份）。
#
# 自动化流程 MUST NOT 执行 --apply；重启时机须人工确认。

set -euo pipefail

DEFAULT_CONFIG="/etc/frp/frpc-remote.toml"
CONFIG="$DEFAULT_CONFIG"
APPLY=0
NO_RESTART=0
REMOVE=0
MARK_BEGIN="# >>> fenix-obsidian (managed by frp/apply.sh) >>>"
MARK_END="# <<< fenix-obsidian <<<"

for arg in "$@"; do
  case "$arg" in
    --config) shift_next=1 ;;
    --apply) APPLY=1 ;;
    --no-restart) NO_RESTART=1 ;;
    --remove) REMOVE=1 ;;
    -h|--help) grep '^#' "$0" | head -14; exit 0 ;;
    *) if [ "${shift_next:-0}" = "1" ]; then CONFIG="$arg"; shift_next=0; else echo "未知参数：$arg" >&2; exit 2; fi ;;
  esac
done
# 处理 --config <path> 与 --config=<path> 两种写法
if [ "${shift_next:-0}" = "1" ]; then
  echo "--config 需要路径参数" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SNIPPET="$SCRIPT_DIR/frpc-remote.snippet.toml"

if [ ! -f "$CONFIG" ]; then
  echo "配置不存在：$CONFIG" >&2
  exit 1
fi
if [ ! -f "$SNIPPET" ]; then
  echo "片段不存在：$SNIPPET" >&2
  exit 1
fi

has_block() { grep -qF "$MARK_BEGIN" "$CONFIG"; }

# frpc verify：只解析配置、不连接 frps；frpc 不在 PATH 时视为通过（返回 0）
verify_config() {
  command -v frpc >/dev/null 2>&1 || return 0
  local err
  err="$(mktemp)"
  if ! frpc verify -c "$CONFIG" >"$err" 2>&1; then
    echo "frpc 配置校验失败：$(tail -1 "$err")" >&2
    rm -f "$err"
    return 1
  fi
  rm -f "$err"
  return 0
}

# 重启后等待 frpc@remote 进入 active（配置错误时 systemd 会反复 activating）
wait_frpc_active() {
  local i
  for i in $(seq 1 16); do
    [ "$(systemctl is-active frpc@remote 2>/dev/null)" = "active" ] && return 0
    sleep 0.5
  done
  echo "frpc@remote 未进入 active：" >&2
  journalctl -u frpc@remote -n 4 --no-pager -o cat 2>/dev/null | tail -3 >&2
  return 1
}

if [ "$REMOVE" = "1" ]; then
  if ! has_block; then
    echo "未发现本脚本追加的片段，无需回滚。"
    exit 0
  fi
  BACKUP="$CONFIG.bak-$(date +%Y%m%d-%H%M%S)"
  cp "$CONFIG" "$BACKUP"
  echo "已备份到 $BACKUP"
  TMP="$(mktemp)"
  awk -v b="$MARK_BEGIN" -v e="$MARK_END" 'index($0, b) {skip=1; next} index($0, e) {skip=0; next} !skip' "$CONFIG" > "$TMP"
  mv "$TMP" "$CONFIG"
  echo "已移除片段。若 frpc 在运行，请人工择机重启：systemctl restart frpc@remote"
  exit 0
fi

if has_block; then
  echo "片段已存在（幂等，跳过追加）。"
  if [ "$APPLY" = "1" ] && [ "$NO_RESTART" = "0" ]; then
    verify_config || exit 1
    echo "按 --apply 重启 frpc@remote（所有隧道瞬断数秒）…"
    systemctl restart frpc@remote
    wait_frpc_active || exit 1
  fi
  exit 0
fi

# ── 将追加内容预览 ─────────────────────────────────────────────────
echo "== 将追加到 $CONFIG 的内容（片段）=="
echo "-----"
cat "$SNIPPET"
echo "-----"

echo ""
echo "⚠⚠⚠  --apply 会 systemctl restart frpc@remote：所有既有隧道（SSH 22222 / DSH 3080 / dashboard 8787 …）瞬断数秒。"
echo "⚠⚠⚠  请在人工确认的时机执行；本脚本默认 dry-run，不改任何文件。"

if [ "$APPLY" != "1" ]; then
  echo ""
  echo "（dry-run 结束；确认后执行：bash frp/apply.sh --config $CONFIG --apply）"
  exit 0
fi

# ── 应用 ───────────────────────────────────────────────────────────
BACKUP="$CONFIG.bak-$(date +%Y%m%d-%H%M%S)"
cp "$CONFIG" "$BACKUP"
echo "已备份到 $BACKUP"

{ echo ""; echo "$MARK_BEGIN"; cat "$SNIPPET"; echo "$MARK_END"; } >> "$CONFIG"
echo "片段已追加。"

# 重启前预检：frpc 对配置严格解码，任一未知字段即启动失败 → 全部隧道中断。
# 用 frpc verify 解析（不连接 frps），失败则回滚配置、不碰运行中的 frpc。
verify_config || { cp "$BACKUP" "$CONFIG"; echo "配置校验失败，已回滚到 $BACKUP（未重启 frpc，隧道未受影响）" >&2; exit 1; }

if [ "$NO_RESTART" = "1" ]; then
  echo "--no-restart：跳过 systemctl restart frpc@remote（改动在下次重启后生效）"
else
  echo "重启 frpc@remote（所有隧道瞬断数秒）…"
  systemctl restart frpc@remote
  # 重启后 frpc 未 active → 自动回滚，避免全部隧道长时间中断
  wait_frpc_active || { cp "$BACKUP" "$CONFIG"; systemctl restart frpc@remote; echo "已回滚配置到 $BACKUP 并重启 frpc。详见 journalctl -u frpc@remote" >&2; exit 1; }
fi

# ── 探测：本地服务 + 经 frps 公网侧的真实隧道 ───────────────────────
probe_tcp() {
  local host="$1" port="$2" name="$3"
  if timeout 3 bash -c "</dev/tcp/$host/$port" 2>/dev/null; then
    echo "[OK]   $name ($host:$port)"
  else
    echo "[FAIL] $name ($host:$port)"
  fi
}
FRPS_HOST="$(sed -nE 's/^[[:space:]]*serverAddr[[:space:]]*=[[:space:]]*"?([^"]+)"?.*/\1/p' "$CONFIG" | head -1)"
FRPS_HOST="${FRPS_HOST:-home.icyfenix.cn}"
# 隧道在 frps 侧注册是异步的：active 后立即探测会误报 FAIL
sleep 3
echo ""
echo "== 本地服务 =="
probe_tcp 127.0.0.1 3080 "DSH 3080"
probe_tcp 127.0.0.1 8787 "dashboard 8787"
echo "== 隧道探测（经 frps $FRPS_HOST）=="
probe_tcp "$FRPS_HOST" 22222 "SSH 22222"
probe_tcp "$FRPS_HOST" 3080  "DSH 3080"
probe_tcp "$FRPS_HOST" 8787  "dashboard 8787"
if command -v curl >/dev/null 2>&1; then
  code="$(curl -k -s -o /dev/null -w '%{http_code}' --max-time 8 "https://$FRPS_HOST:27123/healthz" || echo 000)"
  if [ "$code" = "200" ]; then
    echo "[OK]   fenix-obsidian /healthz (https://$FRPS_HOST:27123)"
  else
    echo "[FAIL] fenix-obsidian /healthz（HTTP $code；网关未启动属预期，先 install.sh --server）"
  fi
fi
echo ""
echo "完成。回滚：恢复 $BACKUP 后重启 frpc@remote（或 bash frp/apply.sh --config $CONFIG --remove）。"
