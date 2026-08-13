from __future__ import annotations

import threading
import time
from pathlib import Path

from .powerlog import PowerLogState, newest_power_log


class LiveTracker:
    def __init__(self, explicit_log: Path | None = None, poll_interval: float = 0.25):
        self.explicit_log = explicit_log
        self.poll_interval = poll_interval
        self.state = PowerLogState()
        self.path: Path | None = None
        self._offset = 0
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="power-log-tracker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def snapshot(self) -> dict:
        with self._lock:
            result = self.state.snapshot()
            result["log_path"] = str(self.path) if self.path else ""
            result["log_found"] = bool(self.path)
            return result

    def _run(self) -> None:
        while not self._stop.is_set():
            candidate = self.explicit_log or newest_power_log()
            if candidate and candidate != self.path:
                self.path = candidate
                self._offset = 0
                with self._lock:
                    self.state = PowerLogState()
            if self.path and self.path.exists():
                size = self.path.stat().st_size
                if size < self._offset:
                    self._offset = 0
                if size > self._offset:
                    with self.path.open("r", encoding="utf-8", errors="replace") as handle:
                        handle.seek(self._offset)
                        lines = handle.readlines()
                        self._offset = handle.tell()
                    with self._lock:
                        self.state.consume(lines)
            time.sleep(self.poll_interval)
