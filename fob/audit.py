"""审计日志：JSONL，按日滚动（audit-YYYYMMDD.jsonl），与状态库同目录。

字段：ts / principal / ip / op / arg(≤200字) / status / ms / request_id。
MUST NOT 记录 token、cookie、资料内容或片段。
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.Lock()

# 审计不泄密：任何值中出现的 token 形态字符串（fob_ + 长随机串）都会被掩码
_TOKEN_RE = re.compile(r"fob_[A-Za-z0-9_\-]{20,}")


def audit_dir(state_db: Path) -> Path:
    return state_db.parent


def audit_path(state_db: Path, ts: datetime | None = None) -> Path:
    ts = ts or datetime.now(timezone.utc)
    return audit_dir(state_db) / f"audit-{ts.strftime('%Y%m%d')}.jsonl"


def append(state_db: Path, op: str, principal: str = "anonymous", ip: str = "",
           arg: str = "", status: int | str = 0, ms: int = 0, request_id: str = "") -> dict:
    """追加一行审计（线程安全、原子截断）。"""
    if isinstance(arg, str):
        arg = _TOKEN_RE.sub("fob_…", arg)[:200]
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "principal": principal or "anonymous",
        "ip": ip,
        "op": op,
        "arg": arg,
        "status": status,
        "ms": int(ms),
        "request_id": request_id,
    }
    path = audit_path(state_db)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    with _LOCK:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    return rec


def read(state_db: Path, tail: int = 50, op: str | None = None) -> list[dict]:
    """读取审计：全量扫描当日之前的文件代价可控（个人规模）；--tail 取最后 N 行。"""
    d = audit_dir(state_db)
    files = sorted(d.glob("audit-*.jsonl"))
    out: list[dict] = []
    for path in files:
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if op and rec.get("op") != op:
                        continue
                    out.append(rec)
        except OSError:
            continue
    return out[-tail:]
