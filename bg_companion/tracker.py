from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .powerlog import PowerLogState, newest_power_log


POOL_MEMORY = Path.home() / "Library/Application Support/Battlegrounds Companion/last-card-pool.json"
POOL_RACES = {"Beast", "Demon", "Dragon", "Elemental", "Mech", "Murloc", "Naga", "Pirate", "Quilboar", "Undead"}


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
        self._loading = False
        self._pool_races = self._load_pool_memory()
        self._pool_source = "previous_game" if self._pool_races else "global"

    @staticmethod
    def _load_pool_memory() -> list[str]:
        try:
            payload = json.loads(POOL_MEMORY.read_text(encoding="utf-8"))
            races = sorted({str(race) for race in payload.get("races", []) if race in POOL_RACES})
            return races if len(races) == 5 else []
        except (OSError, ValueError, TypeError):
            return []

    def set_pool_races(self, races: list[str]) -> bool:
        clean = sorted({str(race) for race in races if race in POOL_RACES})
        if len(clean) != 5:
            return False
        with self._lock:
            changed = clean != self._pool_races
            self._pool_races = clean
            self._pool_source = "current_game"
            if changed:
                try:
                    POOL_MEMORY.parent.mkdir(parents=True, exist_ok=True)
                    temporary = POOL_MEMORY.with_suffix(".tmp")
                    temporary.write_text(json.dumps({"races": clean}, ensure_ascii=False) + "\n", encoding="utf-8")
                    temporary.replace(POOL_MEMORY)
                except OSError:
                    pass
        return True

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
            result["loading"] = self._loading
            result["pool_races"] = list(self._pool_races)
            result["pool_source"] = self._pool_source
            return result

    def _run(self) -> None:
        while not self._stop.is_set():
            candidate = self.explicit_log or newest_power_log()
            if candidate and candidate != self.path:
                self.path = candidate
                self._offset = 0
                with self._lock:
                    self.state = PowerLogState()
                    self._loading = True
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
                        if any("CREATE_GAME" in line for line in lines):
                            self._pool_source = "previous_game" if self._pool_races else "global"
                        self.state.consume(lines)
                        self._loading = False
            time.sleep(self.poll_interval)
