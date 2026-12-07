# UltraWorkSpace Plugin Development Guide

> This document is intended for third-party plugin developers and describes how to develop plugins for UltraWorkSpace.
> All interfaces described here match the behavior of the current plugin host SDK V1.0; for a runnable example,
> see the demo plugin `com.sanytron.uws.plguindemo`.
>
> Convention: `ctx` throughout this document refers to the `PluginContext` object injected by the host (see §5).

---

## Table of Contents

1. [Quick Start: Build a Plugin in 10 Minutes](#1-quick-start)
2. [Directory Structure and Installation](#2-directory-structure-and-installation)
3. [manifest.json Field Reference](#3-manifestjson-field-reference)
4. [Plugin Entry Point and Lifecycle](#4-plugin-entry-point-and-lifecycle)
5. [PluginContext API Reference](#5-plugincontext-api-reference)
6. [Card Development](#6-card-development)
7. [Card Arguments (args)](#7-card-arguments-args)
8. [Actions](#8-actions)
9. [Internationalization (i18n)](#9-internationalization-i18n)
10. [Web Configuration Page (Panel)](#10-web-configuration-page-panel)
11. [Messaging Channel with CoreBar App Plugins](#11-messaging-channel-with-corebar-app-plugins)
12. [Data Persistence](#12-data-persistence)
13. [Debugging and Logging](#13-debugging-and-logging)
14. [Release Checklist](#14-release-checklist)
15. [FAQ and Common Pitfalls](#15-faq-and-common-pitfalls)

---

## 1. Quick Start

A minimal runnable plugin needs only two files:

```
my-plugin/
├── manifest.json
└── main.py
```

**manifest.json**

```json
{
  "id": "com.example.hello",
  "name": "Hello Plugin",
  "version": "1.0.0",
  "versionCode": 1,
  "sdkVersion": "1.0",
  "actions": [
    { "id": "ping", "name": "Ping" }
  ]
}
```

**main.py**

```python
class Plugin:
    def on_start(self, ctx):
        ctx.log("hello plugin started")

    def on_action(self, action_id, args):
        if action_id == "ping":
            return {"pong": True}
```

Put it into the plugin directory (see §2) and restart UltraWorkSpace (or refresh on the plugin management page); the plugin
will then be discovered and loaded. "Ping" appears in the action list of the scene configuration.

### 1.1 Suggested Development Workflow

1. Write the manifest + main.py skeleton first and get loading working;
2. Add actions / cards one at a time, and restart the host to verify after each change;
3. Log with `ctx.log()` and troubleshoot with the log file (see §13);
4. Once you need a UI, bring in cards (see §6) and the Web configuration page (see §10).

---

## 2. Directory Structure and Installation

### 2.1 Standard Directory Structure

```
<plugin-folder>/
├── manifest.json          # required: plugin metadata (§3)
├── main.py                # required: entry file (can be renamed/relocated via manifest.mainFile)
├── res/
│   ├── string/            # optional: i18n language files (§9)
│   │   ├── default.json   #   fallback file (mandatory once i18n is used)
│   │   └── zh-CN.json
│   ├── cardlayout/        # optional: card layout files (§6)
│   │   └── weather.json
│   └── image/             # optional: image resources (read via ctx.get_image)
│       └── icon.png
├── panel/                 # optional: Web configuration page static files (§10)
│   └── status.html
└── plugin.json            # optional: plugin-private metadata (not parsed by the host; keeps manifest clean)
```

### 2.2 Packaging Format (zip)

The plugin package used for distribution and installation is a **zip archive** whose internal structure MUST match 2.1,
and **`manifest.json` MUST be at the archive root** — you cannot wrap the plugin in an extra folder:

```
my-plugin.zip
├── manifest.json        ← must be at the zip root (not inside a subfolder)
├── main.py
├── res/
│   └── cardlayout/
│       └── weather.json
└── panel/
    └── status.html
```

Compare:

```
✅ my-plugin.zip → manifest.json / main.py / res/...   (the root directly contains the plugin content)
❌ my-plugin.zip → my-plugin/manifest.json ...         (one extra directory level, installation is rejected)
```

The installer validates whether `manifest.json` exists at the zip root; if not, it fails immediately and reports
`manifest.json must be at zip root — please repack without wrapping the
plugin in an extra folder`. The most common mistake is selecting the **entire plugin
folder** in a file manager and choosing "compress"; the correct approach is to enter the plugin folder, select all its
contents, and then compress.

### 2.3 Installation Location

The plugin directory goes under the host's plugin manifest directory (Windows default):

```
%APPDATA%\Sanytron\UltraWorkSpace\plugins\<plugin-folder>\
```

The host automatically discovers `manifest.json` in subdirectories at startup. File names do not matter; it is
recommended that the directory name match the last segment of the plugin id to make troubleshooting easier.

### 2.4 Version Compatibility (sdkVersion)

The manifest **MUST declare `sdkVersion`** (e.g. `"1.0"`), otherwise the host refuses to load it.
It is a semantic version string (`major.minor[.patch]`, patch is optional); the host parses it into
an integer triple and **compares numerically segment by segment** (not as strings). The rules are:

- Plugin version > host version → rejected (the host is too old);
- Equal → compatible;
- Host > plugin → allowed directly when the major version is the same (minor/patch upgrades are backward compatible);
  when crossing major versions, the decision follows the host's list of incompatible changes.

When a plugin upgrade uses new APIs, you should raise its own `sdkVersion` accordingly.

---

## 3. manifest.json Field Reference

The manifest is the single entry point for plugin metadata. It MUST be **strict JSON** (no comments, no trailing commas), UTF-8,
and the root MUST be an Object. The host can accomplish discovery, display, i18n expansion, and route registration
**without executing any plugin code**.

### 3.1 Top-Level Fields

| Field | Required | Type | Default | Description |
|---|---|---|---|---|
| `id` | ✅ | string | directory name | Globally unique identifier; naming rules below |
| `name` | ✅ | string | — | Display name; `@string/` allowed |
| `version` | ✅ | string | — | Semantic version, display only |
| `versionCode` | ✅ | int | — | Monotonically increasing integer, used for upgrade comparison |
| `sdkVersion` | ✅ | string | — | Target SDK version; missing means rejection |
| `author` | ❌ | string | `""` | Author |
| `description` | ❌ | string | `""` | Short description; may contain line breaks; `@string/` allowed |
| `isolation` | ❌ | string | `"thread"` | `"thread"` thread isolation / `"process"` process isolation |
| `mainFile` | ❌ | string | `"main.py"` | Entry file; may include a subdirectory (`"src/run"`) |
| `config` | ❌ | object | `{}` | Host configuration items; currently supports `config.web` (§10) |
| `actions` | ❌ | array | `[]` | Action list (§8) |
| `cards` | ❌ | array | `[]` | Card list (§6) |

**id naming rules (mandatory)**: composed of lowercase letters/digits only, separated by `.`, each segment MUST start
with a letter (length ≥ 1), and at least 3 segments are recommended overall. Examples:

- ✅ `com.example.myplugin`, `com.sanytron.panel.clock`
- ❌ `MyPlugin` (contains uppercase) ❌ `com.example.2fa` (segment starts with a digit) ❌ `com.example..x` (empty segment)

**Field tolerance**: missing fields fall back to defaults; fields with a wrong type are ignored; unknown fields are passed
through unchanged without error. Only a missing manifest / a root that is not a JSON Object / a JSON parse failure makes
the plugin invalid.

### 3.2 Choosing isolation

| Value | Behavior | Suitable for |
|---|---|---|
| `"thread"` (default) | The plugin runs in a dedicated thread of the host Python process | The vast majority of plugins |
| `"process"` | A separate Python child process; faults are fully isolated; startup is 2–3 seconds slower | Unreliable dependencies (third-party SDKs), plugins requiring strong isolation |

All APIs in this document behave identically in both modes, so no compatibility code is needed.

---

## 4. Plugin Entry Point and Lifecycle

The host looks up the `Plugin` class in the entry file and instantiates it (the constructor argument is `ctx`), then drives the
following callbacks. **All callbacks may be plain functions or `async def`**, and the host will await them correctly.

```python
class Plugin:
    def __init__(self, ctx):
        self.ctx = ctx

    def on_start(self, ctx):
        """Plugin startup (called after import completes). Do initialization: read config, start timers, start the panel server.
        Raising an exception makes the plugin fail to load (the management page shows error)."""

    def on_stop(self, ctx):
        """Plugin shutdown. Clean up resources: stop threads, close files, close the HTTP server.
        If it does not return within 5 seconds, the plugin is marked zombie and removed from routing."""

    def on_action(self, action_id: str, args: dict):
        """Action entry point (§8). The return value is passed back to the caller unchanged (must be JSON-serializable)."""

    def on_app_message(self, package_name: str, message):
        """Optional: receive messages sent by CoreBar App plugins (§11).
        The return value is returned to the device as the reply payload.result."""
```

### 4.1 Writing Background Threads Correctly

Once `on_start` returns, the host considers the plugin ready, so long-running background work (polling, listening) should
be placed in a dedicated thread. The thread must exit on stop; use `ctx.wait_stop()`:

```python
import threading

class Plugin:
    def on_start(self, ctx):
        self._stop_evt = ctx.stop_event      # or poll with ctx.wait_stop
        self._t = threading.Thread(target=self._poll_loop, daemon=True)
        self._t.start()

    def _poll_loop(self):
        while not self.ctx.wait_stop(timeout=5.0):
            ...                               # wake up every 5 seconds and do one round of work

    def on_stop(self, ctx):
        pass                                  # wait_stop has been set by the host, so the thread exits naturally
```

---

## 5. PluginContext API Reference

`ctx` is injected by the host and is the only channel for interacting with the host.

### 5.1 Properties

| Property | Type | Description |
|---|---|---|
| `ctx.plugin_id` | str | Plugin id (the manifest `id`) |
| `ctx.data_dir` | str | Plugin persistent data directory `<home>/files/` (§12) |
| `ctx.cache_dir` | str | Plugin cache directory `<home>/cache/` (the host may clear the whole directory, so the plugin must be able to rebuild) |
| `ctx.home_dir` | str | Plugin data root `<pluginData>/<plugin_id>` (owned by the host; direct read/write is forbidden) |
| `ctx.web_port` | int/None | HTTP port allocated by the host (non-None only when `config.web: true`) |
| `ctx.web_token` | str/None | Access token allocated by the host |
| `ctx.locale` | str/None | Current host language (e.g. `"zh-CN"`) |
| `ctx.stop_event` | threading.Event | Stop signal (`is_stopping()` / `wait_stop()` wrap it) |

Directory isolation (Android style): `home_dir` is the host-managed area, and `settings.json` is fixed at the root
(accessed only via `load_settings` / `save_settings`); the plugin may freely read and write only `files/` and
`cache/`, so mistakes cannot pollute host metadata.

### 5.2 Methods

```python
ctx.log(message: str, level: str = "info")
# Write a plugin log (§13). level can be "debug" / "info" / "warning" / "error".
# Any print() output is also captured into the same log.

ctx.get_string(key: str, locale: str = None) -> str | None
# Read an i18n string (§9). locale defaults to the current host language.

ctx.get_card_layout(name: str) -> dict | None
# Read the res/cardlayout/<name>.json layout and return a deep-copied dict.
# name accepts "@cardlayout/weather", "weather", "weather.json", and may include a subdirectory.
# Returns None if the file is missing / the path escapes / it is not a JSON object.

ctx.get_image(name: str) -> str | None
# Read res/image/<name> and return a "data:image/png;base64,..." data URL.
# Browsers (the plugin web configuration panel) support data: URLs; the device-side card renderer
# does NOT accept data: image URLs — in cards, use Text icons (emoji) or https image addresses,
# and do not put the return value of get_image into a card layout / dataModel.
# Supports png/jpg/jpeg/gif/svg/webp/bmp/ico, and may include a subdirectory.
# Returns None if missing or the extension is unknown.

ctx.card_instances() -> list[CardInstance]
# Read all current card instances of this plugin (synchronous RPC). CardInstance fields:
#   instance_id: str   # instance id (shortuuid generated by the host; use it when pushing)
#   card_id: str       # card type id (manifest cards[].id)
#   args: dict         # instance arguments (default already filled in by the host)
# Note: this is a synchronous call; do not call it repeatedly on high-frequency paths such as on_action (see §15 pitfall 1).
#    Cache a snapshot instead and refresh it when a cardsChanged notification arrives.

ctx.on_card_config_change(callback)
# Register a callback: the host calls it after the user adds/removes cards or modifies arguments.
# The callback should call ctx.card_instances() again and refresh pushes according to the new configuration.

ctx.on_layout_state(callback)
# Register a callback (instance_id, current_layout_id): when a data push fails (1004) because the layoutId
# does not match the binding on the device, the host forwards the layoutId actually bound on the device.
# Typical scenario: after a plugin restart the in-memory state is reset, but the device still shows the old page —
# in the callback, compare current_layout_id with the layout the plugin expects, and if they differ, re-push
# the layout + data to force synchronization.

ctx.device_layout_id(instance_id) -> str | None
# The layoutId reported by the device during the most recent 1004 mismatch (cached value); None means no mismatch yet.

ctx.heartbeat()
# Application-level liveness heartbeat: plugins that own a long-lived thread/loop should call it once per loop iteration.
# Detection is enabled only when the manifest declares a heartbeat configuration:
#   "heartbeat": { "intervalMs": 1000, "timeoutMs": 6000 }
# process isolation: if the host receives no heartbeat for longer than timeoutMs, it restarts the sandbox (up to 3 times;
#                once exhausted, the plugin is marked zombie and the user must re-enable it);
# thread  isolation: the host only logs a warning (a hung thread cannot be safely terminated).
# For plugins that do not declare this configuration, calling heartbeat() has no side effects.

ctx.push_card_layout(instance_id: str, layout: dict = None,
                      layout_path: str = None, layout_version: int = 0)
# Push / update a card layout. Choose one of layout (inline tree) or layout_path (a file path
# relative to the plugin directory). layout_version MUST increase monotonically (counted independently per card).

ctx.push_card_data(instance_id: str, data: dict, layout_version: int)
# Push card data (high-frequency refresh goes here). layout_version MUST match the current layout version
# of that card; mismatched data is rejected by the device.

ctx.send_app_message(package_name: str, message, plugin_id: str = None,
                   timeout: float = 6.0) -> dict | None
# Send a message to a CoreBar-side Android App plugin (§11).
# message can be any JSON-serializable value (str/int/list/dict…).
# Returns {"ok": True} on success; {"ok": False, "code": ..., "message": ...} on failure;
# returns None if the host bridge is unavailable.

ctx.load_settings() -> dict
ctx.save_settings(data: dict)
# Read/write plugin-private settings (settings.json is fixed at the root of home_dir; the host may also write
# config.web credentials into it, so do not manipulate this file by other means). Use this directly for simple key-value settings.
```

---

## 6. Card Development

A card is a **data-driven UI** on the CoreBar strip display: the plugin pushes a layout (an a2ui JSON tree) and
data, and the device is responsible for rendering.

> **Renderer Reference Implementation**
> Device-side rendering is implemented by [a2ui-android](https://github.com/yaobin-kid/a2ui-android).
> In addition to standard a2ui components, it provides several custom extensions (such as `style` colors/corner radius,
> `stateStyles` pressed states, etc.; see §6.3 / §6.4). When you encounter a
> property in a layout that this guide does not cover, the source code of that project is authoritative.

### 6.1 Defining a Card

```json
"cards": [
  {
    "id": "current_weather",       // card type id, unique within the plugin
    "name": "@string/card_weather",// display name (required), used in the drag-card list / CoreBar tab
    "singleton": true,             // true = only one instance can be dragged onto CoreBar
    "layout": "@cardlayout/weather",   // layout file, i.e. res/cardlayout/weather.json
    "width": 240,                  // display width on the device (px), default 160
    "args": { ... }                // instance argument schema (§7)
  }
]
```

| Field | Description |
|---|---|
| `id` | Type key. Multiple instances of the same card share it; the instance id is generated by the host, and the plugin does not care about its format |
| `name` | **Required**. The card name shown to the user in the UI; supports `@string/` internationalization; if missing, the host skips the card and records an error. The id is a key for programs, so do not show the id to users directly |
| `singleton` | MUST be `false` for multi-instance cards (e.g. weather for several cities) |
| `layout` | Accepts a string only: `"@cardlayout/<name>"` or a relative path `"res/cardlayout/weather.json"`; **omitted = empty card**, and the layout is pushed entirely at runtime by `push_card_layout` |
| `width` | 60–1200, automatically clamped when out of range; only affects `param.width` of the deployment envelope |

### 6.2 Layout File (a2ui Format)

A layout is an array of a2ui commands, typically composed of three steps: create a surface → build the component tree → feed data:

```json
[
  { "version": "v0.9",
    "createSurface": { "surfaceId": "weather", "catalogId": "basic_catalog" } },

  { "version": "v0.9",
    "updateComponents": {
      "surfaceId": "weather",
      "components": [
        { "id": "root",   "component": "Card",   "child": "col" },
        { "id": "col",    "component": "Column", "children": ["title", "temp"] },
        { "id": "title",  "component": "Text",   "variant": "h2", "text": "${city} Weather" },
        { "id": "temp",   "component": "Text",   "text": {"path": "/temp"} }
      ]
    } },

  { "version": "v0.9",
    "updateDataModel": {
      "surfaceId": "weather",
      "path": "/",
      "value": { "temp": "23°C Cloudy" }
    } }
]
```

Key points:

- Components are referenced by `id` (`child`/`children`); data binding uses `{"path": "/xxx"}` pointing to
  a dataModel path — afterwards you only need `push_card_data` to update the value under `/`, without re-pushing the layout;
- When you write a template such as `"${city}"` in `text`, the value is taken from the dataModel;
- Interactive components such as buttons report events via `action.event`, and the events are converted by the host into calls to
  plugin actions (§8).

### 6.3 Component Style (style)

All components support `style`; common properties:

| Property | Type | Description |
| --- | --- | --- |
| `background` | color string or object | Shorthand `"#FF112233"`, or an object: `color` / `gradientColors` / `gradientOrientation` / `cornerRadius` / `strokeWidth` / `strokeColor` / `clipToOutline` |
| `padding` | number or array | A single number applies to all four sides; array order is `[left, top, right, bottom]`; `paddingHorizontal` / `paddingVertical` are also available |
| `textColor` / `textSize` / `textStyle` | — | Applied recursively to child TextViews; `textStyle` accepts `normal` / `bold` / `italic` / `boldItalic` |
| `elevation` / `alpha` | number | elevation is in dp; alpha ranges from 0 to 1 |
| `stateStyles` | object | Background overrides for states such as pressed/disabled; see §6.4 |

`gradientOrientation` accepts: `TOP_BOTTOM` / `BOTTOM_TOP` / `LEFT_RIGHT` / `RIGHT_LEFT` / `TL_BR` / `BL_TR` / `TR_BL` / `BR_TL`.

### 6.4 State Styles (stateStyles)

`stateStyles` provides state backgrounds for interactive controls; the value of each key has exactly the same specification as the `background` object (either a solid-color shorthand or a full object):

| key | State | Applicable components |
| --- | --- | --- |
| `pressed` | Finger held down | Button (all variants) / Tabs |
| `disabled` | `enabled = false` | All components |
| `checked` | Selected | CheckBox / ChoicePicker / Tabs |
| `focused` | Focused | Button / input controls |

State matching order is disabled → pressed → checked → focused; if none match, it falls back to the top-level `background`.

```json
{
  "id": "btnPrimary",
  "component": "Button",
  "variant": "filled",
  "child": "btnText",
  "style": {
    "background": { "color": "#FFF59E0B", "cornerRadius": 12 },
    "stateStyles": {
      "pressed":  { "color": "#FFD97706", "cornerRadius": 12 },
      "disabled": { "color": "#FFBDBDBD", "cornerRadius": 12 }
    },
    "textColor": "#FF141821",
    "textSize": 16,
    "textStyle": "bold",
    "padding": [14, 10, 14, 10]
  }
}
```

Note: once you set a custom `background` on a Button, also provide `stateStyles.pressed`.
A custom background overrides the renderer's default ripple press feedback, so a button without a pressed state
will have no visual response when pressed.

### 6.5 Runtime Push: Two Modes

**Mode A: static layout + dynamic data (recommended)**

Declare `layout` in the manifest and let the plugin push only data:

```python
def _refresh(self, inst):
    self.ctx.push_card_data(inst.instance_id,
                            {"temp": "23°C", "city": "Beijing"},
                            layout_version=1)
```

**Mode B: fully runtime layout**

Do not write `layout` in the manifest; the plugin pushes the layout itself on startup / configuration change, then pushes data:

```python
def _start_card(self, inst):
    layout = self.ctx.get_card_layout("tick")        # read from res/cardlayout/tick.json
    self.ctx.push_card_layout(inst.instance_id,
                              layout=layout, layout_version=1)
    self.ctx.push_card_data(inst.instance_id, {"count": 0}, layout_version=1)
```

When you need to switch layouts (e.g. a secondary page), call `push_card_layout` again with `layout_version` incremented by 1,
and then push data matching that version.

### 6.6 Instance Lifecycle and Data Flow

```
User drags a card into CoreBar
  → the host generates an instanceId, writes the default arguments into the configuration, and deploys it to the device
Plugin on_start / cardsChanged
  → ctx.card_instances() to get instances → push the initial layout and data → start periodic refresh
User modifies card arguments
  → the host saves the configuration → notifies cardsChanged → the plugin re-reads instances and refreshes with the new args
User deletes a card / disables the plugin
  → the host stops pushing; disabling does not delete the configuration, and instances are restored as-is after re-enabling
```

---

## 7. Card Arguments (args)

`args` declares "which fields the user can configure"; based on it, the host **automatically renders a configuration form**
(the configuration button at the top-right of the card), persists it per instance after saving, and the plugin reads it via
`ctx.card_instances()[i].args`.

### 7.1 Argument Descriptor Object

| Field | Required | Description |
|---|---|---|
| `type` | ✅ | Control type, see the table below |
| `label` | ✅ | Form label; `@string/` allowed |
| `required` | ❌ | Only a red asterisk in the UI; the host does not enforce validation |
| `default` | ❌ | Pre-filled value of the form; the plugin side should also use it as the default |
| `min` / `max` | ❌ | Effective only for `int`/`float` |

### 7.2 Supported Types (6)

| `type` | Form control | Value received by the plugin | Additional fields |
|---|---|---|---|
| `int` | Number input | Integer | `min`, `max`, `default` |
| `float` | Decimal input (3 decimal places) | Floating-point number | `min`, `max`, `default` |
| `bool` | Checkbox | Boolean | `default` |
| `string` | Single-line text box | String | `default` |
| `select` | Dropdown | `value` of the selected option | `options[]`, `default` |
| `object` | Nested group | Dictionary | `properties: {}` (recursively supports all types) |

Full example:

```json
"args": {
  "city":   { "type": "string", "label": "City", "default": "Beijing" },
  "days":   { "type": "int",    "label": "Days", "default": 3, "min": 1, "max": 7 },
  "ratio":  { "type": "float",  "label": "Ratio", "default": 0.5, "min": 0.0, "max": 1.0 },
  "notify": { "type": "bool",   "label": "Change notification", "default": true },
  "unit":   {
    "type": "select", "label": "Unit", "default": "celsius",
    "options": [
      { "value": "celsius",    "label": "Celsius" },
      { "value": "fahrenheit", "label": "Fahrenheit" }
    ]
  },
  "headers": {
    "type": "object", "label": "Advanced options",
    "properties": {
      "retries": { "type": "int", "label": "Retry count", "default": 3, "min": 0, "max": 10 }
    }
  }
}
```

The `options` of `select` supports the shorthand form (`"options": ["GET", "POST"]`, where the value is the label) as well as the
full form above, and they can be mixed.

### 7.3 Dynamic Arguments: `dynamic` + `schemaGetter`

When the argument list can only be **determined at runtime** (dropdown options come from user data, external APIs, etc.), do not write a
fixed schema; instead, declare a helper action:

```json
"cards": [
  { "id": "dynamic_card",
    "args": { "dynamic": true, "schemaGetter": "schema.my_fields" } }
],
"actions": [
  { "id": "schema.my_fields", "internal": true, "args": {} }
]
```

Before rendering the configuration form, the host calls `schema.my_fields`, and the plugin returns the schema dict:

```python
def on_action(self, action_id, args):
    if action_id == "schema.my_fields":
        return {
            "server": {"type": "string", "label": "Server", "default": "http://..."},
            "mode":   {"type": "select", "label": "Mode", "options": ["fast", "slow"]}
        }
```

Note: the action referenced by `schemaGetter` **MUST be explicitly declared in actions**; usually add
`"internal": true` to keep it out of the user action list. Dynamic and static fields can coexist (fixed fields are rendered
first, dynamic fields are appended).

---

## 8. Actions

An action is a callable entry point that the plugin exposes to the host UI / scene editor. Users configure actions
and arguments in a scene, and when triggered, the host calls the plugin's `on_action(action_id, args)`.

```json
"actions": [
  { "id": "send_alert",                      // unique within the plugin
    "name": "Send Alert",                    // UI display name; @string/ allowed
    "description": "Push an alert to the phone",
    "args": {                                // argument schema, same format as §7
      "text":  { "type": "string", "label": "Content", "required": true },
      "level": { "type": "select", "label": "Level", "default": "info",
                 "options": ["info", "warn", "error"] }
    }
  },
  { "id": "schema.internal_only", "internal": true, "args": {} }
]
```

| Field | Description |
|---|---|
| `internal: true` | Does not appear in the UI action list; only for internal / dynamic schema callbacks |

Choose either of the two implementation styles:

```python
# style 1: unified entry point
class Plugin:
    def on_action(self, action_id, args):
        if action_id == "send_alert":
            return {"sent": True, "level": args.get("level", "info")}

# style 2: handler dict (the host dispatches by this when there is no on_action method)
class Plugin:
    def __init__(self, ctx):
        self.actions = {"send_alert": self._send_alert}
```

**Constraints and recommendations**:

- Actions that will be called externally **MUST be declared** in the manifest (the host routes by allowlist, and an undeclared
  id returns `ACTION_NOT_FOUND`); the exception is `on_app_message`, which does not need to be declared (§11);
- The return value must be JSON-serializable, and the host passes it back to the caller unchanged;
- A single call times out after about 10 seconds, returning `PLUGIN_TIMEOUT`. For long tasks, run them in a background thread and
  return an accepted result immediately;
- **Do not perform synchronous RPC in `on_action`** (such as `ctx.card_instances()`), as it blocks the
  plugin event loop (see §15 pitfall 1).

---

## 9. Internationalization (i18n)

All user-facing strings in the manifest and in args may be written as `@string/<key>`, and the host expands them recursively according to
the host language. Plugins that do not need i18n can write literals directly without creating a resource directory.

### 9.1 File Organization

```
res/string/
├── default.json     # mandatory (fallback)
├── zh.json          # optional: shared translations for the Chinese family
├── zh-CN.json       # Simplified Chinese specific (overrides zh.json)
└── en-US.json
```

Each file is `{ "key": "string" }`, and all values must be strings.

### 9.2 Lookup Chain

```
host language zh-CN: zh-CN.json → zh.json → default.json → return the key itself
```

(Returning the key itself makes missing translations easy to spot.) A specific file takes precedence over a prefix file.

### 9.3 Runtime Lookup

```python
text = ctx.get_string("card_weather_title")          # according to the current host language
text = ctx.get_string("greeting", locale="en-US")    # explicit language
```

---

## 10. Web Configuration Page (Panel)

A plugin can ship its own local Web page (opened in a browser / embedded in the host) for complex configuration,
account sign-in, and other interactions that forms cannot accommodate.

**manifest**:

```json
"config": { "web": true }
```

The host then allocates `ctx.web_port` / `ctx.web_token` (both are None when `config.web: false` or omitted). It is recommended to use the host's built-in
bottle (vendored, no pip install needed) plus the startup helper:

```python
import bottle

app = bottle.Bottle()

@app.get("/api/health")
def health():
    return {"ok": True}

class Plugin:
    def on_start(self, ctx):
        if ctx.web_port is None:
            return                      # web not enabled, skip
        from plugin_host.web import startPanelServer
        startPanelServer(
            app,
            port=ctx.web_port,
            token=ctx.web_token,        # the helper validates query/header tokens automatically
            rootDir="./panel",          # optional: static file directory (/ points to index.html)
        )
```

Key points:

- `startPanelServer` only saves boilerplate (daemon thread + CORS + static routes + token
  validation); you can skip it and call `app.run()` directly, but **you MUST implement token validation yourself** — every
  request must validate `ctx.web_token` and return 403 on mismatch;
- Three ways to pass the token: `?token=xxx`, `X-Panel-Token: xxx`,
  `Authorization: Bearer xxx`;
- bottle does not support WebSocket; if you need it, bundle the dependency in the plugin directory and start it yourself.

---

## 11. Messaging Channel with CoreBar App Plugins

A PC plugin can **exchange messages** with a CoreBar-side Android App plugin. This is a generic data channel:
the host only relays, and the semantics of `message` are entirely defined by the plugin and the App. Both sides are single-instance,
so "plugin id + App package name" is enough to identify the two communicating parties.

### 11.1 PC Plugin → App (`ctx.send_app_message`)

```python
result = ctx.send_app_message("com.test.music", {"cmd": "play", "track": 42})
if result is None:
    ...   # host bridge unavailable (host/device not ready, etc.)
elif result.get("ok"):
    ...   # confirmed by the device
else:
    ...   # result["code"] / result["message"]
```

`message` can be any JSON value such as a string, number, array, or object.

### 11.2 App → PC Plugin (`on_app_message` callback)

Messages sent by the device are dispatched by the host to the plugin's **`on_app_message`** method (implementation optional,
and **no** declaration in the manifest actions is needed):

```python
def on_app_message(self, package_name: str, message):
    # package_name: Android package name of the sender
    # message: any JSON value; types are preserved as-is (str stays str, dict stays dict)
    self.ctx.log(f"msg from {package_name}: {message}")
    return {"received": True}     # the return value goes back to the device; without a return, result is null
```

Reply behavior: the plugin returns normally → the device receives 200 (`payload.result` is the return value); the plugin
raises an exception → 500; the plugin does not implement the callback → 500 (`HANDLER_NOT_FOUND`); the host is not ready
→ 503.

---

## 12. Data Persistence

- **Plugin-private settings**: `ctx.save_settings({...})` / `ctx.load_settings()`, stored
  in the plugin data directory and retained with the plugin (not deleted on uninstall).
- **Card instance configuration**: managed by the host (`pluginData/cards/<pluginId>.json`); the plugin reads only
  (`ctx.card_instances()`) and must not write this file itself.
- Files can be created freely under the plugin data directory `ctx.data_dir` (`<home>/files/`) and are retained with the
  plugin; put temporary files in `ctx.cache_dir` (`<home>/cache/`, which the host may clear at any time) and
  implement rebuild logic. Both are isolated subdirectories, so mistakes cannot affect the host's `settings.json`.

---

## 13. Debugging and Logging

```python
ctx.log("card started: %s" % inst.instance_id)              # info
ctx.log("retry in 5s", level="warning")
ctx.log("payload: %r" % data, level="debug")
```

- Logs carry a timestamp and a `plugin:<id>` prefix; `print()` output is captured as well;
- The log file is located in the system Temp directory (Windows: `%TEMP%\ultra_plugin.log`;
  process-isolated plugins have a separate log). Start here when troubleshooting;
- Errors such as plugin load failures / action timeouts are also shown in the status area of the plugin management page;
- Common error codes: `ACTION_NOT_FOUND` (action not declared in the manifest),
  `PLUGIN_TIMEOUT` (longer than about 10 seconds), `PLUGIN_ZOMBIE` (on_stop did not return within the timeout),
  `HANDLER_NOT_FOUND` (`on_app_message` not implemented but an App message was received).

---

## 14. Release Checklist

Confirm each item before release:

- [ ] `manifest.json` passes strict JSON validation (no comments / trailing commas)
- [ ] `id` conforms to Java package format and is globally unique
- [ ] `sdkVersion` is declared and does not exceed the host version
- [ ] `name` / `version` / `versionCode` are filled in, and `versionCode` is **greater** than the previous version (a prerequisite for upgrade installation)
- [ ] All actions that will be called externally are declared in `actions`
- [ ] The action referenced by the dynamic schema `schemaGetter` exists and is declared
- [ ] `layout` uses strings only (`@cardlayout/<name>` or a relative path)
- [ ] i18n is done: `res/string/default.json` exists, and all keys have fallback values
- [ ] `on_stop` can return within 5 seconds (threads can exit, the server can be closed)
- [ ] `on_action` contains no synchronous RPC / long blocking
- [ ] When `config.web: true`, every HTTP request validates the token
- [ ] Packaging = the entire plugin directory (including manifest.json / main.py / res/ / panel/)

---

## 15. FAQ and Common Pitfalls

**1. The plugin hangs after calling `ctx.card_instances()` / all cards stop refreshing**

`card_instances()` is a synchronous RPC; calling it directly on the plugin event loop thread (`on_action`, card push
callbacks, etc.) blocks the entire loop. The correct approach: pull once in `on_start` / cardsChanged, cache a snapshot,
and use the cache in actions.

**2. The card pushes data but nothing is displayed**

The device validates data pushes by layoutId, and rejects (1004) any push that does not match the currently bound layout.
For the same layout, it is recommended to keep the layoutId fixed — do not increment the id or version just to refresh data;
push the layout first to establish the binding, and subsequent data pushes will naturally match the device. When a plugin
restart and similar events cause the device-side binding to become out of sync, register the `ctx.on_layout_state` callback to obtain the layoutId actually bound on the device,
and if it differs from what the plugin expects, re-push the layout to force synchronization (together with `ctx.device_layout_id`).

**3. Arguments changed in the configuration form, but the plugin does not respond**

The plugin MUST register `ctx.on_card_config_change(callback)` and re-read instances in the callback;
registering without re-reading, or reading only once in `on_start`, means new values are never received.

**4. Images from `ctx.get_image` are not displayed on the device after being placed in a card layout**

`get_image` returns a `data:` base64 URL. Browsers support it, but the device-side card renderer
does not accept `data:` image URLs, and plain http images are also blocked by the system cleartext policy.
In cards, use Text icons (emoji) instead of small images, or use https image addresses reachable from the device;
`get_image` is suitable for use in the plugin's own web configuration panel.

**5. I cannot see my action in the scene**

Confirm that the manifest `actions` declares that id and does not set `internal: true`. That flag
means "card-event only" — the scene configuration does not show it, but it can still be triggered by card button events;
any action that is used only with cards and is meaningless to scenes should be marked with it.

**6. The plugin shows invalid on the management page**

Check in order: is there a `manifest.json` in the directory? Can the JSON be parsed? Is the root an Object? Is the `id` format
valid? Is `sdkVersion` declared? Does the `.py` file pointed to by `mainFile` exist?

**7. The plugin does not start after disabling and re-enabling**

First look at the thread traceback in `%TEMP%\ultra_plugin.log`, and check whether `on_start` threw an exception
(e.g. it references a nonexistent resource directory); `%TEMP%\ultra_host.log` can confirm whether the
`plugin.setEnabled` RPC returned successfully.

---

## Appendix: Demo Plugin

The companion demo plugin `com.sanytron.uws.plguindemo` covers most of the features in this document, and reading it side by side is recommended
(directory per §2.3 installation location):

| Feature | Corresponding content |
|---|---|
| Basic actions / multi-type arguments | action `ping` / `timer.apply` |
| Runtime layout deployment | card `focus_timer` (no layout in the manifest; the plugin pushes the layout itself at startup, then refreshes data every second) |
| State styles (stateStyles) | `stateStyles.pressed` on all card buttons (§6.4) |
| Multi-level pages / data-driven grid | card `browser` (level 1: 4-cell categories + level 2: 6-cell sites, bindings inlined into the layout, switching in a single message) |
| Event buttons / PC browser linkage | browser.open_url opens a site on the PC hosting the plugin (event context inlines the url) |
| Text emoji icons | all card icons (the device does not support data:/http images; see §15 pitfall 4) |
| Background threads / push self-healing | focus_timer countdown thread / browser layout re-push (guards against 30762 loss) |
| Web panel | Timer / AppLink tabs (`config.web: true`) |
| App message channel | `on_app_message` (timer remote control) / `ctx.send_app_message` (session-complete notification) |
| Data persistence | storage.py (`load_settings` / `save_settings` wrappers) |
