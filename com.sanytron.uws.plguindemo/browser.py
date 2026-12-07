"""Browser Links module — a two-level bookmark card.

Demonstrates:
  - two-level runtime layouts: a 2x2 category grid (home) and a 3x2 link
    page per category, both pushed with ctx.push_card_layout
  - single-message inline push: page content is static per layout, so every
    dataModel binding in the template is resolved against build_data() by
    _inline_paths() and shipped inside the updateComponents message itself
    -- no separate data push, no 30762/30761 race, no refresh flicker
  - the ``browser.open_url`` event: link tiles carry their target url as an
    inlined literal in the event context; the plugin opens the browser on
    the PC the plugin runs on, no device browser involved
  - button events (browser.open_category / browser.home) for level switching
  - layout re-deploy self-heal for dropped 30762 pushes

Icons are emoji Text glyphs on purpose: the device renderer rejects
``data:`` image URLs and its http image loading is blocked by the app's
cleartext policy, so Text icons are the only channel that always works.
The panel's /image route + logo files stay in place for the day the
device app allows cleartext http.
"""

from __future__ import annotations

import threading
import time
import webbrowser

LAYOUT_HOME = "browser_home"
LAYOUT_LINKS = "browser_list"


CATEGORIES = [
    {"key": "dev", "name": "Development", "icon": "\U0001F6E0"},
    {"key": "ai", "name": "AI", "icon": "\U0001F916"},
    {"key": "media", "name": "Media", "icon": "\U0001F3AC"},
    {"key": "social", "name": "Social", "icon": "\U0001F4AC"},
]

LINKS: dict[str, list[tuple[str, str, str]]] = {
    "dev": [
        ("GitHub", "https://github.com", "\U0001F419"),
        ("Stack Overflow", "https://stackoverflow.com", "\U0001F4DA"),
        ("MDN", "https://developer.mozilla.org", "\U0001F4D6"),
        ("Python", "https://www.python.org", "\U0001F40D"),
        ("Qt", "https://www.qt.io", "\u2699"),
        ("CMake", "https://cmake.org", "\U0001F527"),
    ],
    "ai": [
        ("ChatGPT", "https://chatgpt.com", "\u2728"),
        ("Claude", "https://claude.ai", "\U0001F9E0"),
        ("Gemini", "https://gemini.google.com", "\u264A"),
        ("HF", "https://huggingface.co", "\U0001F917"),
        ("DeepSeek", "https://chat.deepseek.com", "\U0001F433"),
        ("Kimi", "https://kimi.moonshot.cn", "\U0001F319"),
    ],
    "media": [
        ("YouTube", "https://www.youtube.com", "\u25B6"),
        ("Bilibili", "https://www.bilibili.com", "\U0001F4FA"),
        ("iQIYI", "https://www.iqiyi.com", "\U0001F39E"),
        ("Youku", "https://www.youku.com", "\U0001F3A5"),
        ("Spotify", "https://open.spotify.com", "\U0001F3B5"),
        ("Netflix", "https://www.netflix.com", "\U0001F37F"),
    ],
    "social": [
        ("Zhihu", "https://www.zhihu.com", "\U0001F4A1"),
        ("Weibo", "https://weibo.com", "\U0001F310"),
        ("Reddit", "https://www.reddit.com", "\U0001F47D"),
        ("X", "https://x.com", "\u2716"),
        ("Telegram", "https://telegram.org", "\u2708"),
        ("Discord", "https://discord.com", "\U0001F3AE"),
    ],
}


def _lookup(data, path: str):
    """Resolve a dataModel path like '/links/0/url' against a data dict."""
    node = data
    for part in path.strip("/").split("/"):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def _inline_paths(node, data):
    """Replace every pure ``{"path": "/x/y"}`` binding with its literal value.

    Bindings that carry extra keys (e.g. functionCall args that mix paths and
    literals) or point outside ``data`` are left untouched.
    """
    if isinstance(node, dict):
        if set(node.keys()) == {"path"}:
            try:
                return _lookup(data, node["path"])
            except (KeyError, IndexError, ValueError, TypeError):
                return node
        return {k: _inline_paths(v, data) for k, v in node.items()}
    if isinstance(node, list):
        return [_inline_paths(v, data) for v in node]
    return node


class _BrowserState:
    """State machine for one browser card instance."""

    def __init__(self, module: "BrowserModule", inst):
        self.m = module
        self.inst = inst
        self.lock = threading.Lock()
        self.view = "home"          # "home" | "links"
        self.category = None
        # Millisecond epoch base: monotonically larger than any version the
        # device has seen from a previous run, without persisting a counter.
        self.layout_version = int(time.time() * 1000)
        self._redeploys = 0
        self._next_deploy = 0.0
        self._last_resync = 0.0

    # -- pushes -----------------------------------------------------------

    def _layout_name(self) -> str:
        return LAYOUT_HOME if self.view == "home" else LAYOUT_LINKS

    def push_layout(self) -> None:
        try:
            doc = self.m.ctx.get_card_layout(self._layout_name())
            if doc is None:
                self.m.ctx.log(f"layout not found: {self._layout_name()}", "warn")
                return
            # Static page + static data: inline every data binding into the
            # component tree and ship a single updateComponents message
            components = _inline_paths(doc.get("components", []), self.build_data())
            self.m.ctx.push_card_layout(
                self.inst.instance_id, layout=components,
                layout_version=self.layout_version,
                layout_id=f"{self.m.ctx.plugin_id}.{self._layout_name()}.v1")
        except Exception as exc:  # noqa: BLE001
            self.m.ctx.log(f"browser push_layout failed: {exc}", "warn")

    def start(self) -> None:
        self.push_layout()
        # self-heal: re-deploy in case the first push is dropped by the device
        self._redeploys = 2
        self._next_deploy = time.monotonic() + 0.8

    def tick(self) -> None:
        with self.lock:
            if self._redeploys > 0 and time.monotonic() >= self._next_deploy:
                self._redeploys -= 1
                self._next_deploy = time.monotonic() + 1.2
                self.push_layout()

    # -- navigation ---------------------------------------------------------

    def open_category(self, category: str) -> bool:
        if category not in LINKS:
            return False
        with self.lock:
            self.view = "links"
            self.category = category
            self.layout_version += 1
            self.push_layout()
            self._redeploys = 2
            self._next_deploy = time.monotonic() + 1.0
        self.m.ctx.log(f"browser -> links/{category} (v{self.layout_version})")
        return True

    def go_home(self) -> bool:
        with self.lock:
            if self.view == "home":
                return True
            self.view = "home"
            self.category = None
            self.layout_version += 1
            self.push_layout()
            self._redeploys = 2
            self._next_deploy = time.monotonic() + 1.0
        self.m.ctx.log(f"browser -> home (v{self.layout_version})")
        return True

    # -- device-state resync ----------------------------------------------

    def on_device_layout(self, current_layout_id: str) -> None:
        """Host reported the layoutId actually bound on the device (via a 1004
        mismatch). If it is not the page this state expects, the device and
        the plugin have diverged (e.g. the plugin restarted while the device
        was on level 2) -- force the device back onto the plugin's page.
        """
        expected = f"{self.m.ctx.plugin_id}.{self._layout_name()}.v1"
        if current_layout_id == expected:
            return
        self.resync(current_layout_id)

    def resync(self, device_layout_id: str) -> None:
        now = time.monotonic()
        with self.lock:
            if now - self._last_resync < 2.0:
                return
            self._last_resync = now
            self.layout_version += 1
            self.push_layout()
            self._redeploys = 2
            self._next_deploy = now + 1.0
        self.m.ctx.log(f"browser resync: device on {device_layout_id}, "
                       f"forcing {self._layout_name()} (v{self.layout_version})")

    # -- data ---------------------------------------------------------------

    def build_data(self) -> dict:
        data = {"instanceId": self.inst.instance_id}
        if self.view == "home":
            data["title"] = "Browser Links"
            data["cats"] = [
                {"name": c["name"], "key": c["key"], "icon": c["icon"]}
                for c in CATEGORIES
            ]
        else:
            cat = next(c for c in CATEGORIES if c["key"] == self.category)
            data["title"] = cat["name"]
            data["links"] = [
                {"name": name, "url": url, "icon": icon}
                for name, url, icon in LINKS[self.category]
            ]
        return data

    def live_state(self) -> dict:
        with self.lock:
            return {"instanceId": self.inst.instance_id,
                    "view": self.view, "category": self.category,
                    "layoutVersion": self.layout_version}


class BrowserModule:
    """Owns all browser card instances."""

    def __init__(self, ctx):
        self.ctx = ctx
        self._lock = threading.Lock()
        self._states: dict[str, _BrowserState] = {}
        self._thread = None
        self._stop_flag = threading.Event()
        # Device-side page sync: the host forwards the layoutId actually bound
        # on the device whenever a data push fails with 1004 -- plugin restarts
        # would otherwise leave the device stranded on a page the plugin no
        # longer knows about.
        ctx.on_layout_state(self._on_layout_state)

    def _on_layout_state(self, instance_id: str, current_layout_id: str) -> None:
        state = self._states.get(instance_id)
        if state is not None:
            state.on_device_layout(current_layout_id)

    # -- lifecycle -----------------------------------------------------------

    def start(self, instances) -> None:
        for inst in instances:
            if inst.card_id == "browser":
                self._states[inst.instance_id] = _BrowserState(self, inst)
        self._thread = threading.Thread(
            target=self._run, name="browser-tick", daemon=True)
        self._thread.start()
        for state in self._states.values():
            state.start()
        self.ctx.log(f"browser module: {len(self._states)} card(s)")

    def stop(self) -> None:
        self._stop_flag.set()

    def _run(self) -> None:
        while not self._stop_flag.wait(0.5):
            for state in self._states.values():
                state.tick()

    def on_cards_changed(self, instances) -> None:
        with self._lock:
            wanted = {i.instance_id: i for i in instances if i.card_id == "browser"}
            for gone in set(self._states) - set(wanted):
                self._states.pop(gone)
            for inst_id, inst in wanted.items():
                if inst_id not in self._states:
                    state = _BrowserState(self, inst)
                    self._states[inst_id] = state
                    state.start()

    # -- actions -----------------------------------------------------------------

    def open_category(self, args: dict) -> dict:
        state = self._states.get(str(args.get("instanceId", "")))
        if state is None:
            return {"ok": False, "msg": "unknown instance"}
        category = str(args.get("category", ""))
        if not state.open_category(category):
            return {"ok": False, "msg": f"unknown category: {category}"}
        return {"ok": True, "view": "links", "category": category}

    def go_home(self, args: dict) -> dict:
        state = self._states.get(str(args.get("instanceId", "")))
        if state is None:
            return {"ok": False, "msg": "unknown instance"}
        state.go_home()
        return {"ok": True, "view": "home"}

    def open_url(self, args: dict) -> dict:
        """Open the url in the PC's default browser (webbrowser module).

        Works from two contexts: browser card tiles (args carry the inlined
        instanceId + url) and scene actions (url only, no card instance).
        The card acts as a desktop shortcut pad: the url always opens on the
        machine the plugin runs on, never on the device.
        """
        url = str(args.get("url", ""))
        if not url.startswith(("http://", "https://")):
            return {"ok": False, "msg": f"bad url: {url}"}
        threading.Thread(target=webbrowser.open, args=(url,),
                         name="browser-open", daemon=True).start()
        self.ctx.log(f"open in pc browser: {url}")
        return {"ok": True, "url": url}

    def live_states(self) -> list[dict]:
        return [s.live_state() for s in self._states.values()]
