"""UWS Demo Suite — main.py.

Plugin entry point. Two feature modules, each demonstrating a different
aspect of the UltraWorkSpace plugin SDK V1.0:

  focus_timer  runtime layout switching, device buttons, background
               countdown thread, persistence, app messaging
  browser      two-level runtime layouts (category grid -> link list),
               data-driven tiles with site logos served over LAN http,
               and the renderer built-in ``openUrl`` functionCall for
               opening pages in the device browser without round-trips

The web panel (config.web=true) exposes the global configuration and the
aggregated data of both modules; per-card configuration stays in the
card args editor.
"""

from __future__ import annotations

import os

from plugin_host.api.context import PluginContext

from .storage import Storage
from .focus_timer import FocusTimerModule
from .browser import BrowserModule
from .webapp import build_app


class Plugin:
    def __init__(self, ctx: PluginContext):
        self.ctx = ctx
        self._started = False
        self.storage = Storage(ctx)
        self.timer = FocusTimerModule(ctx, self.storage)
        self.browser = BrowserModule(ctx)

    # -- lifecycle -----------------------------------------------------------

    def on_start(self, ctx: PluginContext):
        self._started = True

        if ctx.web_port is not None:
            plugin_dir = os.path.dirname(os.path.abspath(__file__))
            panel_dir = os.path.join(plugin_dir, "panel")
            from plugin_host.web import startPanelServer
            # bind 0.0.0.0: the device fetches card logos over the LAN
            # (see webapp /image route) -- 127.0.0.1 would only serve localhost
            startPanelServer(
                build_app(self),
                host="0.0.0.0",
                port=ctx.web_port,
                token=ctx.web_token,
                rootDir=panel_dir if os.path.isdir(panel_dir) else None,
            )
            ctx.log(f"panel server -> http://127.0.0.1:{ctx.web_port}/?token={ctx.web_token}")

        # 先注册配置变更回调，再读实例：部署可能在本函数执行期间到达，
        # 晚注册会让那次 cardsChanged 通知被静默丢弃
        ctx.on_card_config_change(self._on_cards_changed)

        instances = ctx.card_instances()
        ctx.log(f"cards: {len(instances)} instance(s)")
        self.timer.start(instances)
        self.browser.start(instances)

    def on_stop(self, ctx: PluginContext):
        self._started = False
        self.timer.stop()
        self.browser.stop()

    def _on_cards_changed(self) -> None:
        self.ctx.log("cards changed, re-reading...")
        instances = self.ctx.card_instances()
        self.timer.on_cards_changed(instances)
        self.browser.on_cards_changed(instances)

    # -- app message channel ---------------------------------------------------

    def on_app_message(self, package_name: str, message):
        """Entry for messages coming from an Android app plugin.

        Recognized protocol: {"type": "timer", "command": "start" | "pause" |
        "resume" | "reset" | "status"}. Everything else is rejected with a
        structured error so the app side can detect typos.
        """
        self.ctx.log(f"app.message from {package_name}: {message!r}")
        return self.timer.handle_app_message(package_name, message)

    # -- actions -----------------------------------------------------------------

    def on_action(self, action_id: str, args: dict):
        self.ctx.log(f"action: {action_id} args={args}")
        args = args or {}

        if action_id == "ping":
            return {"pong": True, "plugin": self.ctx.plugin_id,
                    "started": self._started, "locale": self.ctx.locale}

        # --- timer ---
        if action_id == "timer.apply":
            self.timer.apply_defaults(
                int(args.get("focusMinutes", 25)),
                int(args.get("breakMinutes", 5)),
                int(args.get("rounds", 4)))
            return {"ok": True, "defaults": self.timer.defaults()}
        if action_id == "timer.stats":
            return self.timer.stats()
        if action_id in ("timer.toggle", "timer.reset"):
            return self.timer.handle_action(action_id, args)

        # --- browser ---
        if action_id == "browser.open_category":
            return self.browser.open_category(args)
        if action_id == "browser.open_url":
            return self.browser.open_url(args)
        if action_id == "browser.home":
            return self.browser.go_home(args)

        return None
