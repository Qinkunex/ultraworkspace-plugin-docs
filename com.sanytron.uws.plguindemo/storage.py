"""JSON persistence on top of PluginContext.load_settings / save_settings.

All user data of this plugin (timer defaults and session history) lives in
one settings.json document owned by the plugin engine. A single lock keeps
concurrent writers (timer thread, HTTP panel threads) from clobbering each
other.
"""

from __future__ import annotations

import threading
import time
from typing import Any


DEFAULTS: dict[str, Any] = {
    "timer": {"focusMinutes": 25, "breakMinutes": 5, "rounds": 4},
    "timerHistory": [],   # [{date, time, kind, minutes}]
    "notifyPackage": "",  # optional Android app package to notify on session complete
}

HISTORY_KEEP = 100


class Storage:
    def __init__(self, ctx):
        self._ctx = ctx
        self._lock = threading.Lock()
        data = ctx.load_settings()
        merged = {key: value for key, value in DEFAULTS.items()}
        if isinstance(data, dict):
            for key, value in data.items():
                merged[key] = value
        # fill keys that older settings files may lack
        for key, value in DEFAULTS.items():
            if key not in merged:
                merged[key] = value
        self._data = merged

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def update(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self._save_locked()

    # -- generic helpers -------------------------------------------------

    def _save_locked(self) -> None:
        try:
            self._ctx.save_settings(self._data)
        except Exception as exc:  # noqa: BLE001 -- disk full / readonly dir
            self._ctx.log(f"save settings failed: {exc}", "warn")

    # -- timer history ---------------------------------------------------

    def append_history(self, kind: str, minutes: int) -> dict:
        record = {
            "date": time.strftime("%Y-%m-%d"),
            "time": time.strftime("%H:%M:%S"),
            "kind": kind,
            "minutes": int(minutes),
        }
        with self._lock:
            history = self._data.setdefault("timerHistory", [])
            history.append(record)
            del history[:-HISTORY_KEEP]
            self._save_locked()
        return record

    def today_history(self) -> list[dict]:
        today = time.strftime("%Y-%m-%d")
        with self._lock:
            return [dict(r) for r in self._data.get("timerHistory", [])
                    if isinstance(r, dict) and r.get("date") == today]

    def all_history(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._data.get("timerHistory", [])]
