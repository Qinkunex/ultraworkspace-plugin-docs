"""Web panel REST API (bottle).

Panel philosophy: the card args editor configures a single card; the web
panel holds the GLOBAL configuration, the aggregated data and the remote
controls. All endpoints return JSON; errors use {"ok": false, "msg": ...}
with a 4xx status where appropriate.
"""

from __future__ import annotations

import os

import bottle


def build_app(plugin) -> bottle.Bottle:
    app = bottle.Bottle()
    timer = plugin.timer
    browser = plugin.browser
    storage = plugin.storage

    # -- device-facing image service (browser card logos) --------------------
    # The device A2UI renderer loads images over http/https only, so the
    # logos are served from the plugin folder. Requires the panel server to
    # be bound to 0.0.0.0 and the token check in plugin_host.web.

    @app.get("/image/<name>")
    def image(name: str):
        if "/" in name or "\\" in name or ".." in name or not name.endswith(".png"):
            raise bottle.HTTPError(403, "forbidden")
        img_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "res", "image")
        return bottle.static_file(name, root=img_dir, mimetype="image/png")

    def body() -> dict:
        data = bottle.request.json
        return data if isinstance(data, dict) else {}

    def fail(msg: str, code: int = 400):
        return {"ok": False, "msg": msg}, code

    # -- aggregated state (polled by the panel every 2s) -------------------

    @app.get("/api/state")
    def state():
        return {
            "ok": True,
            "plugin": plugin.ctx.plugin_id,
            "notifyPackage": storage.get("notifyPackage", ""),
            "timer": {
                "defaults": timer.defaults(),
                "cards": timer.live_states(),
                "history": storage.today_history(),
            },
            "browser": {
                "cards": browser.live_states(),
            },
        }

    # -- timer ---------------------------------------------------------------

    @app.post("/api/timer/defaults")
    def timer_defaults():
        data = body()
        try:
            focus = int(data.get("focusMinutes", 25))
            brk = int(data.get("breakMinutes", 5))
            rounds = int(data.get("rounds", 4))
        except (TypeError, ValueError):
            return fail("minutes and rounds must be integers")
        if not (1 <= focus <= 180 and 1 <= brk <= 60 and 1 <= rounds <= 20):
            return fail("focus 1-180, break 1-60, rounds 1-20")
        timer.apply_defaults(focus, brk, rounds)
        return {"ok": True, "defaults": timer.defaults()}

    @app.post("/api/timer/control")
    def timer_control():
        command = str(body().get("command", ""))
        if command not in ("start", "pause", "resume", "reset"):
            return fail("command must be start/pause/resume/reset")
        return timer.command(command)

    @app.post("/api/timer/notify")
    def timer_notify():
        """Configure the Android app package to notify on session complete."""
        package = str(body().get("package", "")).strip()
        storage.update("notifyPackage", package)
        return {"ok": True, "package": package}

    # -- app message bridge (panel -> Android app) ---------------------------------

    @app.post("/api/app/message")
    def app_message():
        data = body()
        package = str(data.get("packageName", "")).strip()
        if not package:
            return fail("packageName is required")
        if "message" not in data:
            return fail("message is required")
        result = plugin.ctx.send_app_message(package, data["message"])
        return {"ok": True, "sent": True, "result": result}

    return app
