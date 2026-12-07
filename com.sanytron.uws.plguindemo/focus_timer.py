"""Focus Timer module.

Demonstrates:
  - a runtime-layout card (manifest has no ``layout`` field; the plugin
    pushes res/cardlayout/focus_timer.json via ctx.push_card_layout on start)
  - device button events driving a state machine (timer.toggle/timer.reset)
  - a background countdown thread with monotonic-clock settlement
  - persistence of session history through Storage
  - app messaging: on_app_message commands and a notification pushed to
    an Android app when a focus session completes
"""

from __future__ import annotations

import threading
import time

LAYOUT_MAIN = "focus_timer"


class TimerCardState:
    """Pomodoro state machine for one focus_timer card instance.

    Phases: idle -> focus -> break -> focus ... -> done.
    The countdown is settled against time.monotonic() so occasional
    push latency never slows the timer down.
    """

    def __init__(self, inst, ctx, storage, on_complete):
        self.inst = inst
        self.ctx = ctx
        self.storage = storage
        self._on_complete = on_complete   # callback(kind, minutes)
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self.layout_version = 1
        # pending layout re-deploys (self-heal for dropped 30762 pushes)
        self._redeploys = 0
        self._next_deploy = 0.0

        self._focus = max(1, int(inst.args.get("focusMinutes", 25))) * 60
        self._brk = max(1, int(inst.args.get("breakMinutes", 5))) * 60
        self._rounds = max(1, int(inst.args.get("rounds", 4)))
        self._title = str(inst.args.get("title", "Focus Timer"))
        self._phase = "idle"
        self._running = False
        self._round_done = 0
        self._remaining = float(self._focus)
        self._last = time.monotonic()

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        # Runtime-layout card: the manifest has no layout field, so the
        # plugin deploys the initial layout itself (act=30762) before data.
        self._redeploys = 3
        self._next_deploy = time.monotonic() + 0.8
        self._push_layout(LAYOUT_MAIN)
        self._push()
        self._thread = threading.Thread(
            target=self._run, name=f"card-{self.inst.instance_id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    # -- device button handlers ---------------------------------------------

    def toggle(self) -> None:
        with self._lock:
            if self._phase in ("idle", "done"):
                self._phase = "focus"
                self._round_done = 0
                self._remaining = float(self._focus)
                self._running = True
            else:
                self._running = not self._running
            self._last = time.monotonic()
        self._push()

    def reset(self) -> None:
        with self._lock:
            self._phase = "idle"
            self._running = False
            self._round_done = 0
            self._remaining = float(self._focus)
            self._last = time.monotonic()
        self._push()

    # -- remote control / config ---------------------------------------------

    def command(self, name: str) -> bool:
        """Remote commands from the web panel / app messages."""
        if name == "start":
            self.toggle()
            return True
        if name == "pause":
            with self._lock:
                if self._phase in ("focus", "break") and self._running:
                    self._running = False
                    self._last = time.monotonic()
            self._push()
            return True
        if name == "resume":
            with self._lock:
                if self._phase in ("focus", "break") and not self._running:
                    self._running = True
                    self._last = time.monotonic()
            self._push()
            return True
        if name == "reset":
            self.reset()
            return True
        return False

    def apply_session_config(self, focus_min: int, break_min: int, rounds: int) -> None:
        with self._lock:
            self._focus = max(1, focus_min) * 60
            self._brk = max(1, break_min) * 60
            self._rounds = max(1, rounds)
            if self._phase == "idle":
                self._remaining = float(self._focus)
            self._last = time.monotonic()
        self._push()

    def live_state(self) -> dict:
        with self._lock:
            remaining = int(self._remaining + 0.999)
            return {
                "phase": self._phase,
                "running": self._running,
                "remainingSec": remaining,
                "roundDone": self._round_done,
                "rounds": self._rounds,
                "focusMinutes": self._focus // 60,
                "breakMinutes": self._brk // 60,
            }

    # -- internals ---------------------------------------------------------

    def _run(self) -> None:
        # Layout deploys (initial + view switches) are single-shot pushes that
        # can race with the device side and get dropped; re-deploy a few times
        # so the card self-heals instead of getting stuck on a stale layout.
        while not self._stop.is_set():
            now = time.monotonic()
            if self._redeploys > 0 and now >= self._next_deploy:
                self._redeploys -= 1
                self._next_deploy = now + 1.2
                self._push_layout(LAYOUT_MAIN)
            with self._lock:
                self._settle_locked(time.monotonic())
            self._push()
            if self._stop.wait(1.0):
                break

    def _settle_locked(self, now: float) -> None:
        elapsed = now - self._last
        self._last = now
        if not self._running or self._remaining <= 0:
            return
        self._remaining = max(0.0, self._remaining - elapsed)
        if self._remaining > 0:
            return
        # phase finished
        if self._phase == "focus":
            minutes = int(round(self._focus / 60))
            self._round_done += 1
            try:
                self._on_complete("focus", minutes)
            except Exception:  # noqa: BLE001 -- history write must not kill the timer
                pass
            if self._round_done >= self._rounds:
                self._phase = "done"
                self._running = False
            else:
                self._phase = "break"
                self._remaining = float(self._brk)
        elif self._phase == "break":
            self._phase = "focus"
            self._remaining = float(self._focus)

    def _push_layout(self, name: str) -> None:
        doc = self.ctx.get_card_layout(name)
        components = (doc or {}).get("components") or []
        if not components:
            self.ctx.log(f"timer layout missing: {name}", "error")
            return
        self.layout_version += 1
        self.ctx.push_card_layout(
            self.inst.instance_id,
            layout=components,
            layout_version=self.layout_version,
            layout_id=doc.get("layoutId"),
        )

    def _push(self) -> None:
        try:
            self.ctx.push_card_data(
                self.inst.instance_id, self._build_timer_data(),
                self.layout_version)
        except Exception as exc:  # noqa: BLE001
            self.ctx.log(f"timer push failed: {exc}", "warn")

    def _build_timer_data(self) -> dict:
        with self._lock:
            remaining = self._remaining
            phase, running = self._phase, self._running
            round_done, rounds = self._round_done, self._rounds

        sec = int(remaining + 0.999) if remaining > 0 else 0
        minutes, seconds = divmod(sec, 60)

        if phase == "idle":
            status = "Ready · press Start"
            primary = "Start"
        elif phase == "done":
            status = "All rounds complete"
            primary = "Restart"
        elif phase == "focus":
            status = (f"Focusing · round {min(round_done + 1, rounds)}/{rounds}"
                      if running else f"Paused · round {round_done + 1}/{rounds}")
            primary = "Pause" if running else "Resume"
        else:  # break
            status = "On break" if running else "Break paused"
            primary = "Pause" if running else "Resume"

        return {
            "instanceId": self.inst.instance_id,
            "title": self._title,
            "time": f"{minutes:02d}:{seconds:02d}",
            "status": status,
            "primaryLabel": primary,
            "resetLabel": "Reset",
            "hint": f"{self._focus // 60} min focus / "
                    f"{self._brk // 60} min break / {rounds} rounds",
        }


class FocusTimerModule:
    """Owns all focus_timer card instances plus the timer.* actions."""

    def __init__(self, ctx, storage):
        self.ctx = ctx
        self.storage = storage
        self._lock = threading.Lock()
        self._states: dict[str, TimerCardState] = {}
        self._instances: dict[str, object] = {}

    def start(self, instances: list) -> None:
        # empty initial state -> on_cards_changed acts as the initial start
        self.on_cards_changed(instances)

    def stop(self) -> None:
        with self._lock:
            states = list(self._states.values())
            self._states.clear()
        for state in states:
            state.stop()

    def on_cards_changed(self, instances: list) -> None:
        """Diff against the fresh instance list (called from main)."""
        wanted = {inst.instance_id: inst for inst in instances
                  if inst.card_id == "focus_timer"}
        with self._lock:
            self._instances = dict(wanted)
            removed = [self._states.pop(i) for i in list(self._states.keys())
                       if i not in wanted]
            restart = []
            for inst_id, inst in wanted.items():
                state = self._states.get(inst_id)
                if state is not None and state.inst.args != inst.args:
                    restart.append(self._states.pop(inst_id))
        # stop / start outside the lock (state threads take it too)
        for state in removed + restart:
            state.stop()
        for inst in wanted.values():
            self._start_instance(inst)

    def _start_instance(self, inst) -> None:
        with self._lock:
            if inst.instance_id in self._states:
                return
            state = TimerCardState(inst, self.ctx, self.storage,
                                   self._on_session_complete)
            self._states[inst.instance_id] = state
        state.start()
        self.ctx.log(f"focus_timer started: {inst.instance_id}")

    def _on_session_complete(self, kind: str, minutes: int) -> None:
        self.storage.append_history(kind, minutes)
        self.ctx.log(f"focus session complete: {minutes} min")
        package = str(self.storage.get("notifyPackage", "") or "")
        if package:
            result = self.ctx.send_app_message(package, {
                "type": "timer",
                "event": "sessionComplete",
                "minutes": minutes,
            })
            self.ctx.log(f"notify app {package}: {result}")

    # -- card actions --------------------------------------------------------

    def handle_action(self, action_id: str, args: dict) -> dict:
        instance_id = str(args.get("instanceId", ""))
        with self._lock:
            state = self._states.get(instance_id)
        if state is None:
            self.ctx.log(f"timer action: instance not found ({instance_id})", "warn")
            return {"ok": False, "msg": f"instance not found: {instance_id}"}
        if action_id == "timer.toggle":
            state.toggle()
        elif action_id == "timer.reset":
            state.reset()
        return {"ok": True}

    def command(self, name: str) -> dict:
        with self._lock:
            states = list(self._states.values())
        if not states:
            return {"ok": False, "msg": "no focus_timer card deployed"}
        for state in states:
            state.command(name)
        return {"ok": True}

    def apply_defaults(self, focus_min: int, break_min: int, rounds: int) -> None:
        self.storage.update("timer", {
            "focusMinutes": focus_min,
            "breakMinutes": break_min,
            "rounds": rounds,
        })
        with self._lock:
            states = list(self._states.values())
        for state in states:
            state.apply_session_config(focus_min, break_min, rounds)

    def defaults(self) -> dict:
        return dict(self.storage.get("timer", {}))

    def live_states(self) -> list[dict]:
        with self._lock:
            return [state.live_state() for state in self._states.values()]

    def stats(self) -> dict:
        today = self.storage.today_history()
        focus_records = [r for r in today if r.get("kind") == "focus"]
        return {
            "ok": True,
            "cards": self.live_states(),
            "todaySessions": len(focus_records),
            "todayMinutes": sum(int(r.get("minutes", 0)) for r in focus_records),
            "today": today,
            "all": self.storage.all_history(),
        }

    # -- app message entry ---------------------------------------------------

    def handle_app_message(self, package_name: str, message) -> dict:
        """App-side plugins may remote-control the timer:
        {"type": "timer", "command": "start" | "pause" | "resume" | "reset" | "status"}
        """
        if not isinstance(message, dict) or message.get("type") != "timer":
            return {"ok": False, "code": "UNSUPPORTED",
                    "msg": "expected {type: 'timer', command: ...}"}
        command = str(message.get("command", ""))
        if command == "status":
            with self._lock:
                live = [state.live_state() for state in self._states.values()]
            return {"ok": True, "cards": live}
        if command in ("start", "pause", "resume", "reset"):
            result = self.command(command)
            return dict(result, command=command)
        return {"ok": False, "code": "BAD_COMMAND", "msg": f"unknown command: {command}"}
