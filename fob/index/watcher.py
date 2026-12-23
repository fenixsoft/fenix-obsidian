"""服务端 watcher：轮询 + 去抖，每 index.watch_interval_s 秒（默认 10）增量同步一次。

markport 在网页里的编辑（落盘）会被自动捕获，无需人工触发。
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from .sync import sync_disk

log = logging.getLogger("fob.watcher")


class DiskWatcher:
    """后台轮询线程。去抖：一次 sync 内的变化合并落库，interval 内的连续编辑合并到下一轮。"""

    def __init__(self, root: Path, interval: float = 10.0, embedder=None):
        self.root = Path(root)
        self.interval = float(interval)
        self.embedder = embedder
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_stats: dict | None = None
        self.last_error: str | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self.run_forever, name="fob-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def sync_once(self) -> dict:
        from .. import config
        from . import store

        db = self.root / "index" / "fob.sqlite"
        conn = store.create_db(db)
        try:
            dcfg = config.load_disk(self.root)
            emb = self.embedder
            if emb is None and (dcfg.get("index") or {}).get("embeddings", {}).get("enabled", True):
                from .sync import ensure_embedder

                emb = ensure_embedder(self.root, conn)
            stats = sync_disk(self.root, conn, embedder=emb)
            self.last_stats = stats
            return stats
        finally:
            conn.close()

    def run_forever(self) -> None:
        # 启动即先同步一次（去抖的基准），再进入轮询
        while not self._stop.is_set():
            try:
                self.sync_once()
                self.last_error = None
            except Exception as e:  # 盘被拔走等：记录并继续轮询（盘离线语义由 API 层处理）
                self.last_error = str(e)
                log.warning("watcher 同步失败：%s", e)
            self._stop.wait(self.interval)
