# UltraWorkSpace 插件开发指南

> 本文档面向第三方插件开发者，介绍如何为 UltraWorkSpace 开发插件。文中所有接口
> 均与当前插件引擎 SDK V1.0 行为一致，配套可运行示例见演示插件 `com.sanytron.uws.plguindemo`。
>
> 约定：文中 `ctx` 均指宿主注入的 `PluginContext` 对象（见 §5）。

---

## 目录

1. [快速开始：10 分钟写一个插件](#1-快速开始)
2. [插件目录结构与安装位置](#2-目录结构与安装)
3. [manifest.json 字段参考](#3-manifestjson-字段参考)
4. [插件入口与生命周期](#4-插件入口与生命周期)
5. [PluginContext API 参考](#5-plugincontext-api-参考)
6. [卡片（Cards）开发](#6-卡片开发)
7. [卡片参数（args）](#7-卡片参数args)
8. [动作（Actions）](#8-动作actions)
9. [国际化（i18n）](#9-国际化i18n)
10. [Web 配置页（Panel）](#10-web-配置页panel)
11. [与 CoreBar App 插件的消息通道](#11-与-corebar-app-插件的消息通道)
12. [数据持久化](#12-数据持久化)
13. [调试与日志](#13-调试与日志)
14. [发布检查清单](#14-发布检查清单)
15. [FAQ 与常见坑](#15-faq-与常见坑)

---

## 1. 快速开始

一个最小可运行的插件只需要两个文件：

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

把它放进插件目录（§2），重启 UltraWorkSpace（或在插件管理页刷新），插件即可被
发现并加载。场景配置的动作列表里会出现 "Ping"。

### 1.1 开发流程建议

1. 先写 manifest + main.py 骨架，跑通加载；
2. 逐个添加 actions / cards，每次改动后重启宿主验证；
3. 用 `ctx.log()` 打日志，配合日志文件排查（§13）；
4. 需要界面时再引入卡片（§6）和 Web 配置页（§10）。

---

## 2. 目录结构与安装

### 2.1 标准目录结构

```
<plugin-folder>/
├── manifest.json          # 必需：插件元信息（§3）
├── main.py                # 必需：入口文件（可用 manifest.mainFile 改名/换位置）
├── res/
│   ├── string/            # 可选：i18n 语言文件（§9）
│   │   ├── default.json   #   兜底文件（做了 i18n 就必须有）
│   │   └── zh-CN.json
│   ├── cardlayout/        # 可选：卡片布局文件（§6）
│   │   └── weather.json
│   └── image/             # 可选：图片资源（ctx.get_image 读取）
│       └── icon.png
├── panel/                 # 可选：Web 配置页静态文件（§10）
│   └── status.html
└── plugin.json            # 可选：插件私有元数据（宿主不解析，避免污染 manifest）
```

### 2.2 打包格式（zip）

分发与安装使用的插件包是 **zip 压缩包**，内部结构必须与 2.1 一致，
并且 **`manifest.json` 必须位于压缩包根目录**——不能把插件再套一层文件夹：

```
my-plugin.zip
├── manifest.json        ← 必须在 zip 根目录（不能在子文件夹里）
├── main.py
├── res/
│   └── cardlayout/
│       └── weather.json
└── panel/
    └── status.html
```

对照：

```
✅ my-plugin.zip → manifest.json / main.py / res/...   （根目录直接是插件内容）
❌ my-plugin.zip → my-plugin/manifest.json ...         （多一层目录，安装被拒绝）
```

安装器会校验 zip 根目录是否存在 `manifest.json`，不存在直接失败并提示
`manifest.json must be at zip root — please repack without wrapping the
plugin in an extra folder`。最常见的错误是在文件管理器里对**整个插件
文件夹**点“压缩”，正确做法是进入插件文件夹，全选里面的内容后再压缩。

### 2.3 安装位置

插件目录放在宿主的插件清单目录下（Windows 默认）：

```
%APPDATA%\Sanytron\UltraWorkSpace\plugins\<plugin-folder>\
```

宿主启动时自动发现子目录中的 `manifest.json`。文件名无关，目录名建议与
插件 id 最后一段一致，便于排查。

### 2.4 版本兼容（sdkVersion）

manifest 里 **必须声明 `sdkVersion`**（如 `"1.0"`），否则会被宿主拒绝加载。
它是语义化版本字符串（`major.minor[.patch]`，patch 可省略），宿主解析成
整数三元组后**逐段数值比较**（不是字符串比较），规则：

- 插件版本 > 宿主版本 → 拒绝（宿主太旧）；
- 相等 → 兼容；
- 宿主 > 插件 → 同 major 直接放行（minor/patch 升级向后兼容）；
  跨 major 时按宿主的不兼容变更清单决定。

插件升级用到新 API 时应同步提高自己的 `sdkVersion`。

---

## 3. manifest.json 字段参考

manifest 是插件唯一元信息入口，**严格 JSON**（无注释、无尾逗号），UTF-8，
根必须是 Object。宿主**不执行任何插件代码**就能凭它完成发现、展示、i18n
展开与路由注册。

### 3.1 顶层字段一览

| 字段 | 必填 | 类型 | 默认值 | 说明 |
|---|---|---|---|---|
| `id` | ✅ | string | 目录名 | 全局唯一标识，命名规则见下 |
| `name` | ✅ | string | — | 显示名，可 `@string/` |
| `version` | ✅ | string | — | 语义化版本，仅展示 |
| `versionCode` | ✅ | int | — | 单调递增整数，升级比较用 |
| `sdkVersion` | ✅ | string | — | 目标 SDK 版本，缺失会被拒绝 |
| `author` | ❌ | string | `""` | 作者 |
| `description` | ❌ | string | `""` | 简介，可换行，可 `@string/` |
| `isolation` | ❌ | string | `"thread"` | `"thread"` 线程隔离 / `"process"` 进程隔离 |
| `mainFile` | ❌ | string | `"main.py"` | 入口文件，可带子目录（`"src/run"`） |
| `config` | ❌ | object | `{}` | 宿主配置项，当前支持 `config.web`（§10） |
| `actions` | ❌ | array | `[]` | 动作列表（§8） |
| `cards` | ❌ | array | `[]` | 卡片列表（§6） |

**id 命名规则（强制）**：全小写字母/数字组成，以 `.` 分段，每段必须以字母
开头（长度 ≥ 1），整体建议 ≥ 3 段。示例：

- ✅ `com.example.myplugin`、`com.sanytron.panel.clock`
- ❌ `MyPlugin`（有大写）　❌ `com.example.2fa`（段以数字开头）　❌ `com.example..x`（空段）

**字段容错**：缺失字段按默认值处理；类型错误忽略该字段；未知字段原样透传
不报错。只有 manifest 缺失 / 不是 JSON Object / JSON 解析失败才会导致插件
invalid。

### 3.2 isolation 怎么选

| 值 | 行为 | 适用 |
|---|---|---|
| `"thread"`（默认） | 插件跑在宿主 Python 进程的专属线程里 | 绝大多数插件 |
| `"process"` | 独立 Python 子进程，故障完全隔离，启动慢 2–3 秒 | 不可靠依赖（第三方 SDK）、需要强隔离的插件 |

两种模式下本文所有 API 行为完全一致，不需要写兼容代码。

---

## 4. 插件入口与生命周期

宿主从入口文件中查找 `Plugin` 类并实例化（构造参数为 `ctx`），然后驱动以下
回调。**所有回调都可以是普通函数或 `async def`**，宿主都会正确等待。

```python
class Plugin:
    def __init__(self, ctx):
        self.ctx = ctx

    def on_start(self, ctx):
        """插件启动（导入完成后调用）。做初始化：读配置、起定时器、起 panel server。
        抛异常会导致插件加载失败（管理页显示 error）。"""

    def on_stop(self, ctx):
        """插件停止。清理资源：停线程、关文件、关 HTTP server。
        超过 5 秒未返回会被标记为 zombie 并移出路由。"""

    def on_action(self, action_id: str, args: dict):
        """动作入口（§8）。返回值原样回给调用方（需可 JSON 序列化）。"""

    def on_app_message(self, package_name: str, message):
        """可选：接收 CoreBar App 插件发来的消息（§11）。
        返回值会作为回包 payload.result 返回给设备。"""
```

### 4.1 后台线程的正确写法

`on_start` 返回后宿主就认为插件已就绪，长时间后台工作（轮询、监听）应放
独立线程。线程需要在停止时退出，用 `ctx.wait_stop()`：

```python
import threading

class Plugin:
    def on_start(self, ctx):
        self._stop_evt = ctx.stop_event      # 或用 ctx.wait_stop 轮询
        self._t = threading.Thread(target=self._poll_loop, daemon=True)
        self._t.start()

    def _poll_loop(self):
        while not self.ctx.wait_stop(timeout=5.0):
            ...                               # 每 5 秒醒来干一次活

    def on_stop(self, ctx):
        pass                                  # wait_stop 已被宿主置位，线程自然退出
```

---

## 5. PluginContext API 参考

`ctx` 由宿主注入，是与宿主交互的唯一通道。

### 5.1 属性

| 属性 | 类型 | 说明 |
|---|---|---|
| `ctx.plugin_id` | str | 插件 id（manifest 的 `id`） |
| `ctx.data_dir` | str | 插件持久数据目录 `<home>/files/`（§12） |
| `ctx.cache_dir` | str | 插件缓存目录 `<home>/cache/`（宿主可整目录清理，插件需能重建） |
| `ctx.home_dir` | str | 插件数据根目录 `<pluginData>/<plugin_id>`（宿主所有，禁止直接读写） |
| `ctx.web_port` | int/None | 宿主分配的 HTTP 端口（仅 `config.web: true` 时非 None） |
| `ctx.web_token` | str/None | 宿主分配的访问 token |
| `ctx.locale` | str/None | 当前宿主语言（如 `"zh-CN"`） |
| `ctx.stop_event` | threading.Event | 停止信号（`is_stopping()` / `wait_stop()` 封装了它） |

目录隔离（Android 风格）：`home_dir` 是宿主管控区，`settings.json` 固定在根
（仅经 `load_settings` / `save_settings` 访问）；插件自由读写仅限 `files/` 与
`cache/`，误操作不会污染宿主元数据。

### 5.2 方法

```python
ctx.log(message: str, level: str = "info")
# 写插件日志（§13）。level 可用 "debug" / "info" / "warning" / "error"。
# 任何 print() 输出也会被捕获进同一份日志。

ctx.get_string(key: str, locale: str = None) -> str | None
# 读 i18n 字符串（§9）。locale 缺省用宿主当前语言。

ctx.get_card_layout(name: str) -> dict | None
# 读取 res/cardlayout/<name>.json 布局并返回深拷贝 dict。
# name 支持 "@cardlayout/weather"、"weather"、"weather.json"，可带子目录。
# 文件缺失 / 路径逃逸 / 不是 JSON object 时返回 None。

ctx.get_image(name: str) -> str | None
# 读取 res/image/<name> 并返回 "data:image/png;base64,..." data URL。
# 浏览器（插件 web 配置面板）支持 data: URL；但设备端卡片渲染器不接受
# data: 图片 URL —— 卡片里请用 Text 图标（emoji）或 https 图片地址，
# 不要把 get_image 的返回值放进卡片布局 / dataModel。
# 支持 png/jpg/jpeg/gif/svg/webp/bmp/ico，可带子目录。
# 缺失或未知扩展名返回 None。

ctx.card_instances() -> list[CardInstance]
# 读取本插件当前所有卡片实例（同步 RPC）。CardInstance 字段：
#   instance_id: str   # 实例 id（宿主生成的 shortuuid，推送时用它）
#   card_id: str       # 卡片类型 id（manifest cards[].id）
#   args: dict         # 实例参数（宿主已填好 default）
# 注意：这是同步调用，不要在 on_action 等高频路径上反复调（见 §15 坑 1），
#    建议缓存快照、在 cardsChanged 通知时刷新。

ctx.on_card_config_change(callback)
# 注册回调：用户增删卡片 / 修改参数后宿主会调用它。
# 回调里应重新 ctx.card_instances() 并按新配置刷新推送。

ctx.on_layout_state(callback)
# 注册回调 (instance_id, current_layout_id)：数据推送因 layoutId 与设备端
# 绑定不一致而失败（1004）时，宿主会把设备端实际绑定的 layoutId 转发过来。
# 典型场景：插件重启后内存状态重置，但设备还停留在旧页面 —— 在回调里
# 对比 current_layout_id 与插件期望的布局，不一致则重推布局+数据强制同步。

ctx.device_layout_id(instance_id) -> str | None
# 最近一次 1004 失配时设备端上报的 layoutId（缓存值）；None 表示尚未失配。

ctx.heartbeat()
# 应用层存活心跳：拥有常驻线程/循环的插件应在每一轮循环里调用一次。
# 仅当 manifest 声明了 heartbeat 配置时才启用检测：
#   "heartbeat": { "intervalMs": 1000, "timeoutMs": 6000 }
# process 隔离：宿主超过 timeoutMs 收不到心跳即重启沙箱（最多 3 次，
#               用尽后标记 zombie，需用户重新启用）；
# thread  隔离：宿主只在日志告警（卡死线程无法安全终止）。
# 未声明该配置的插件调用 heartbeat() 无副作用。

ctx.push_card_layout(instance_id: str, layout: dict = None,
                      layout_path: str = None, layout_version: int = 0)
# 推送 / 更新卡片布局。layout（内联树）与 layout_path（相对插件目录的
# 文件路径）二选一。layout_version 必须单调递增（每张卡独立计数）。

ctx.push_card_data(instance_id: str, data: dict, layout_version: int)
# 推送卡片数据（高频刷新走这里）。layout_version 必须与该卡当前布局版本
# 一致，不匹配的数据会被设备拒绝。

ctx.send_app_message(package_name: str, message, plugin_id: str = None,
                   timeout: float = 6.0) -> dict | None
# 发送一条消息给 CoreBar 侧 Android App 插件（§11）。
# message 可以是任意可 JSON 序列化的值（str/int/list/dict…）。
# 成功返回 {"ok": True}；失败返回 {"ok": False, "code": ..., "message": ...}；
# 宿主桥不可用返回 None。

ctx.load_settings() -> dict
ctx.save_settings(data: dict)
# 插件私有配置的读写（settings.json 固定在 home_dir 根，宿主也可能写入
# config.web 凭据，勿用其他方式操作该文件），简单键值配置直接用它。
```

---

## 6. 卡片开发

卡片是 CoreBar 长条屏上的**数据驱动 UI**：插件推送布局（a2ui JSON 树）和
数据，设备负责渲染。

> **渲染器参考实现**
> 设备端渲染由 [a2ui-android](https://github.com/yaobin-kid/a2ui-android) 实现。
> 它除标准 a2ui 组件外还提供若干自定义扩展（如 `style` 颜色/圆角、
> `stateStyles` 按压态等，见 §6.3 / §6.4）。布局里遇到本指南未覆盖的
> 属性时，以该项目源码为准。

### 6.1 定义一张卡片

```json
"cards": [
  {
    "id": "current_weather",       // 卡片类型 id，插件内唯一
    "name": "@string/card_weather",// 显示名称（必填），拖卡列表 / CoreBar 标签展示用
    "singleton": true,             // true=CoreBar 上只能拖一个实例
    "layout": "@cardlayout/weather",   // 布局文件，即 res/cardlayout/weather.json
    "width": 240,                  // 设备上的显示宽度（px），缺省 160
    "args": { ... }                // 实例参数 schema（§7）
  }
]
```

| 字段 | 说明 |
|---|---|
| `id` | 类型键。同款卡片拖多个实例共用它；实例 id 由宿主生成，插件不关心格式 |
| `name` | **必填**。UI 上展示给用户的卡片名称，支持 `@string/` 国际化；缺失时宿主跳过该卡片并记录错误。id 是给程序用的 key，不要直接把 id 展示给用户 |
| `singleton` | 多实例卡片（如多个城市的天气）必须 `false` |
| `layout` | 只接受字符串：`"@cardlayout/<name>"` 或相对路径 `"res/cardlayout/weather.json"`；**缺省 = 空卡**，布局完全由运行时 `push_card_layout` 推送 |
| `width` | 60–1200，越界自动夹紧；只影响部署信封的 `param.width` |

### 6.2 布局文件（a2ui 格式）

布局是一个 a2ui 指令数组，典型由三步组成：建 surface → 建组件树 → 灌数据：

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
        { "id": "title",  "component": "Text",   "variant": "h2", "text": "${city} 天气" },
        { "id": "temp",   "component": "Text",   "text": {"path": "/temp"} }
      ]
    } },

  { "version": "v0.9",
    "updateDataModel": {
      "surfaceId": "weather",
      "path": "/",
      "value": { "temp": "23°C 多云" }
    } }
]
```

要点：

- 组件用 `id` 引用（`child`/`children`），数据绑定用 `{"path": "/xxx"}` 指向
  dataModel 路径——之后只需 `push_card_data` 更新 `/` 下的值，无需重推布局；
- `text` 里写 `"${city}"` 之类模板时会从 dataModel 取值；
- 按钮等交互组件通过 `action.event` 上报事件，事件经宿主转成对插件 action
  的调用（§8）。

### 6.3 组件样式（style）

所有组件都支持 `style`，常用属性：

| 属性 | 类型 | 说明 |
| --- | --- | --- |
| `background` | 色串或对象 | `"#FF112233"` 简写，或对象：`color` / `gradientColors` / `gradientOrientation` / `cornerRadius` / `strokeWidth` / `strokeColor` / `clipToOutline` |
| `padding` | 数字或数组 | 单个数四边相同；数组顺序 `[left, top, right, bottom]`，另可用 `paddingHorizontal` / `paddingVertical` |
| `textColor` / `textSize` / `textStyle` | — | 递归应用到子 TextView；`textStyle` 取 `normal` / `bold` / `italic` / `boldItalic` |
| `elevation` / `alpha` | 数字 | elevation 单位 dp，alpha 取 0～1 |
| `stateStyles` | 对象 | 按下/禁用等状态的背景覆盖，见 §6.4 |

`gradientOrientation` 可用：`TOP_BOTTOM` / `BOTTOM_TOP` / `LEFT_RIGHT` / `RIGHT_LEFT` / `TL_BR` / `BL_TR` / `TR_BL` / `BR_TL`。

### 6.4 状态样式（stateStyles）

`stateStyles` 为交互控件提供状态背景，每个 key 的值与 `background` 对象完全同规格（纯色简写或完整对象均可）：

| key | 状态 | 适用组件 |
| --- | --- | --- |
| `pressed` | 手指按住 | Button（所有 variant）/ Tabs |
| `disabled` | `enabled = false` | 所有组件 |
| `checked` | 选中 | CheckBox / ChoicePicker / Tabs |
| `focused` | 获得焦点 | Button / 输入控件 |

状态匹配顺序为 disabled → pressed → checked → focused，均未命中时回退到顶层 `background`。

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

注意：给 Button 写了自定义 `background` 后，请同时提供 `stateStyles.pressed`。
自定义背景会覆盖渲染器默认的 ripple 按压反馈，缺少 pressed 态时按钮按下将
没有视觉响应。

### 6.5 运行时推送：两种模式

**模式 A：静态布局 + 动态数据（推荐）**

manifest 里声明 `layout`，插件只推数据：

```python
def _refresh(self, inst):
    self.ctx.push_card_data(inst.instance_id,
                            {"temp": "23°C", "city": "北京"},
                            layout_version=1)
```

**模式 B：完全运行时布局**

manifest 不写 `layout`，插件启动 / 配置变化时自己推布局再推数据：

```python
def _start_card(self, inst):
    layout = self.ctx.get_card_layout("tick")        # 从 res/cardlayout/tick.json 读
    self.ctx.push_card_layout(inst.instance_id,
                              layout=layout, layout_version=1)
    self.ctx.push_card_data(inst.instance_id, {"count": 0}, layout_version=1)
```

需要换布局时（如二级页面）再次 `push_card_layout` 并把 `layout_version` 加 1，
然后推匹配版本的数据。

### 6.6 实例生命周期与数据流

```
用户拖卡入 CoreBar
  → 宿主生成 instanceId，default 参数写入配置并部署到设备
插件 on_start / cardsChanged
  → ctx.card_instances() 拿实例 → 推初始布局与数据 → 起定时刷新
用户修改卡片参数
  → 宿主保存配置 → 通知 cardsChanged → 插件重读实例、按新 args 刷新
用户删除卡片 / 禁用插件
  → 宿主停推；禁用不删配置，重新启用后实例原样恢复
```

---

## 7. 卡片参数（args）

`args` 声明"用户能配置哪些字段"，宿主据此**自动渲染配置表单**（卡片右上角
配置按钮），保存后按实例持久化，插件通过 `ctx.card_instances()[i].args` 读到。

### 7.1 参数描述对象

| 字段 | 必填 | 说明 |
|---|---|---|
| `type` | ✅ | 控件类型，见下表 |
| `label` | ✅ | 表单标签，可 `@string/` |
| `required` | ❌ | 仅 UI 红星标记，宿主不强制校验 |
| `default` | ❌ | 表单预填值；插件侧也应以此作缺省值 |
| `min` / `max` | ❌ | 仅 `int`/`float` 生效 |

### 7.2 支持的类型（6 种）

| `type` | 表单控件 | 插件收到的值 | 附加字段 |
|---|---|---|---|
| `int` | 数字输入框 | 整数 | `min`, `max`, `default` |
| `float` | 小数输入框（3 位小数） | 浮点数 | `min`, `max`, `default` |
| `bool` | 勾选框 | 布尔 | `default` |
| `string` | 单行文本框 | 字符串 | `default` |
| `select` | 下拉框 | 选中项的 `value` | `options[]`, `default` |
| `object` | 嵌套分组 | 字典 | `properties: {}`（递归支持全部类型） |

完整示例：

```json
"args": {
  "city":   { "type": "string", "label": "城市", "default": "北京" },
  "days":   { "type": "int",    "label": "天数", "default": 3, "min": 1, "max": 7 },
  "ratio":  { "type": "float",  "label": "比例", "default": 0.5, "min": 0.0, "max": 1.0 },
  "notify": { "type": "bool",   "label": "变更通知", "default": true },
  "unit":   {
    "type": "select", "label": "单位", "default": "celsius",
    "options": [
      { "value": "celsius",    "label": "摄氏度" },
      { "value": "fahrenheit", "label": "华氏度" }
    ]
  },
  "headers": {
    "type": "object", "label": "高级选项",
    "properties": {
      "retries": { "type": "int", "label": "重试次数", "default": 3, "min": 0, "max": 10 }
    }
  }
}
```

`select` 的 `options` 支持简写（`"options": ["GET", "POST"]`，值即标签）与上
面的完整写法，可混用。

### 7.3 动态参数：`dynamic` + `schemaGetter`

参数列表要**运行时才能确定**时（下拉选项来自用户数据、外部接口等），不写
固定 schema，改为声明一个辅助 action：

```json
"cards": [
  { "id": "dynamic_card",
    "args": { "dynamic": true, "schemaGetter": "schema.my_fields" } }
],
"actions": [
  { "id": "schema.my_fields", "internal": true, "args": {} }
]
```

宿主渲染配置表单前会调用 `schema.my_fields`，插件返回 schema dict：

```python
def on_action(self, action_id, args):
    if action_id == "schema.my_fields":
        return {
            "server": {"type": "string", "label": "服务器", "default": "http://..."},
            "mode":   {"type": "select", "label": "模式", "options": ["fast", "slow"]}
        }
```

约定：`schemaGetter` 指向的 action **必须在 actions 里显式声明**，通常加
`"internal": true` 避免出现在用户动作列表。动态与静态字段可共存（固定字段
先渲染，动态字段追加）。

---

## 8. 动作（Actions）

action 是插件暴露给宿主 UI / 场景编辑器的可调用入口，用户在场景里配置动作
及参数，触发时宿主调用插件的 `on_action(action_id, args)`。

```json
"actions": [
  { "id": "send_alert",                      // 插件内唯一
    "name": "发送提醒",                       // UI 显示名，可 @string/
    "description": "推送一条提醒到手机",
    "args": {                                // 参数 schema，格式同 §7
      "text":  { "type": "string", "label": "内容", "required": true },
      "level": { "type": "select", "label": "级别", "default": "info",
                 "options": ["info", "warn", "error"] }
    }
  },
  { "id": "schema.internal_only", "internal": true, "args": {} }
]
```

| 字段 | 说明 |
|---|---|
| `internal: true` | 不出现在 UI 动作列表，仅供内部 / 动态 schema 回调使用 |

实现侧两种写法任选：

```python
# 写法 1：统一入口
class Plugin:
    def on_action(self, action_id, args):
        if action_id == "send_alert":
            return {"sent": True, "level": args.get("level", "info")}

# 写法 2：handler 字典（没有 on_action 方法时宿主按此分发）
class Plugin:
    def __init__(self, ctx):
        self.actions = {"send_alert": self._send_alert}
```

**约束与建议**：

- manifest 里**必须声明**会被外部调用的 action（宿主按白名单路由，未声明的
  id 返回 `ACTION_NOT_FOUND`）；`on_app_message` 例外，它不需要声明（§11）；
- 返回值需可 JSON 序列化，宿主原样回给调用方；
- 单次调用超时约 10 秒，超时返回 `PLUGIN_TIMEOUT`。长任务请在后台线程执行、
  立即返回受理结果；
- **不要在 `on_action` 里做同步 RPC**（如 `ctx.card_instances()`），会阻塞
  插件事件循环（见 §15 坑 1）。

---

## 9. 国际化（i18n）

manifest 与 args 中所有面向用户的字符串都可以写 `@string/<key>`，宿主按宿主
语言递归展开。不需要 i18n 的插件直接写字面量，无需建资源目录。

### 9.1 文件组织

```
res/string/
├── default.json     # 必须有（兜底）
├── zh.json          # 可选：中文族共享翻译
├── zh-CN.json       # 简体中文特有（覆盖 zh.json）
└── en-US.json
```

每个文件是 `{ "key": "字符串" }`，所有 value 必须是 string。

### 9.2 查找链

```
宿主语言 zh-CN：zh-CN.json → zh.json → default.json → 返回 key 本身
```

（返回 key 本身便于发现漏翻译。）具体文件优先于前缀文件。

### 9.3 运行时取值

```python
text = ctx.get_string("card_weather_title")          # 按宿主当前语言
text = ctx.get_string("greeting", locale="en-US")    # 指定语言
```

---

## 10. Web 配置页（Panel）

插件可以自带一个本地 Web 页面（浏览器 / 宿主内嵌打开），用于复杂配置、
账号登录等表单装不下的交互。

**manifest**：

```json
"config": { "web": true }
```

宿主会分配 `ctx.web_port` / `ctx.web_token`（`config.web: false` 或缺省时两者
为 None）。推荐用宿主内置的 bottle（vendor，无需 pip install）+ 启动 helper：

```python
import bottle

app = bottle.Bottle()

@app.get("/api/health")
def health():
    return {"ok": True}

class Plugin:
    def on_start(self, ctx):
        if ctx.web_port is None:
            return                      # 未启用 web，跳过
        from plugin_host.web import startPanelServer
        startPanelServer(
            app,
            port=ctx.web_port,
            token=ctx.web_token,        # helper 自动校验 query/header token
            rootDir="./panel",          # 可选：静态文件目录（/ 指向 index.html）
        )
```

要点：

- `startPanelServer` 只是省样板代码（daemon 线程 + CORS + 静态路由 + token
  校验），可以不用它直接 `app.run()`，但 **token 校验必须自己做**——所有
  请求校验 `ctx.web_token`，不匹配返回 403；
- token 三种传法：`?token=xxx`、`X-Panel-Token: xxx`、
  `Authorization: Bearer xxx`；
- bottle 不支持 WebSocket，需要时在插件目录自带依赖并自行启动。

---

## 11. 与 CoreBar App 插件的消息通道

PC 插件可以与 CoreBar 侧的 Android App 插件**互发消息**。这是通用数据通道：
宿主只做透传，`message` 的语义完全由插件与 App 自定义。两侧都是单实例，用
「插件 id + App 包名」即可定位通信双方。

### 11.1 PC 插件 → App（`ctx.send_app_message`）

```python
result = ctx.send_app_message("com.test.music", {"cmd": "play", "track": 42})
if result is None:
    ...   # 宿主桥不可用（宿主/设备未就绪等）
elif result.get("ok"):
    ...   # 设备已确认
else:
    ...   # result["code"] / result["message"]
```

`message` 可以是字符串、数字、数组、对象等任意 JSON 值。

### 11.2 App → PC 插件（`on_app_message` 回调）

设备发来的消息由宿主分发给插件的 **`on_app_message`** 方法（可选实现，
**无需**在 manifest actions 中声明）：

```python
def on_app_message(self, package_name: str, message):
    # package_name: 发送方 Android 包名
    # message: 任意 JSON 值，类型原样保留（str 仍是 str，dict 仍是 dict）
    self.ctx.log(f"msg from {package_name}: {message}")
    return {"received": True}     # 返回值回给设备；不返回则 result 为 null
```

回包行为：插件正常返回 → 设备收到 200（`payload.result` 为返回值）；插件
抛异常 → 500；插件未实现该回调 → 500（`HANDLER_NOT_FOUND`）；宿主未就绪
→ 503。

---

## 12. 数据持久化

- **插件私有配置**：`ctx.save_settings({...})` / `ctx.load_settings()`，存放
  于插件数据目录，随插件保留（卸载不删）。
- **卡片实例配置**：宿主托管（`pluginData/cards/<pluginId>.json`），插件只读
  （`ctx.card_instances()`），不要自己写这个文件。
- 插件数据目录 `ctx.data_dir`（`<home>/files/`）下可以自由建文件，随插件
  保留；临时文件放 `ctx.cache_dir`（`<home>/cache/`，宿主可随时清空），并
  做好重建逻辑。两者都是隔离子目录，误操作不会波及宿主的 `settings.json`。

---

## 13. 调试与日志

```python
ctx.log("card started: %s" % inst.instance_id)              # info
ctx.log("retry in 5s", level="warning")
ctx.log("payload: %r" % data, level="debug")
```

- 日志带时间戳与 `plugin:<id>` 前缀；`print()` 输出同样被捕获；
- 日志文件位于系统 Temp 目录（Windows：`%TEMP%\ultra_plugin.log`；
  进程隔离插件另有独立日志），排查问题时先看这里；
- 插件加载失败 / 动作超时等错误同时会显示在插件管理页的状态区域；
- 常见错误码：`ACTION_NOT_FOUND`（action 未在 manifest 声明）、
  `PLUGIN_TIMEOUT`（超过约 10 秒）、`PLUGIN_ZOMBIE`（on_stop 超时未返回）、
  `HANDLER_NOT_FOUND`（未实现 `on_app_message` 却收到 App 消息）。

---

## 14. 发布检查清单

发布前逐项确认：

- [ ] `manifest.json` 通过严格 JSON 校验（无注释 / 尾逗号）
- [ ] `id` 符合 Java package 格式且全局唯一
- [ ] `sdkVersion` 已声明且不超过宿主版本
- [ ] `name` / `version` / `versionCode` 已填写，且 `versionCode` 比上一版**更大**（升级安装的前提）
- [ ] 所有会被外部调用的 action 都在 `actions` 里声明
- [ ] 动态 schema 的 `schemaGetter` 指向的 action 存在且已声明
- [ ] `layout` 只用了字符串（`@cardlayout/<name>` 或相对路径）
- [ ] 做了 i18n：`res/string/default.json` 存在，所有 key 有兜底值
- [ ] `on_stop` 能在 5 秒内返回（线程可退出、server 可关闭）
- [ ] `on_action` 里没有同步 RPC / 长阻塞
- [ ] `config.web: true` 时每个 HTTP 请求都校验 token
- [ ] 打包 = 整个插件目录（含 manifest.json / main.py / res/ / panel/）

---

## 15. FAQ 与常见坑

**1. 调了 `ctx.card_instances()` 后插件卡死 / 所有卡片停止刷新**

`card_instances()` 是同步 RPC，在插件事件循环线程（`on_action`、卡片推送
回调等）里直接调用会阻塞整个循环。正确做法：`on_start` / cardsChanged 时
拉一次并缓存快照，动作里用缓存。

**2. 卡片推了数据但没显示**

设备端按 layoutId 校验数据推送，与当前绑定的布局不一致会被拒绝（1004）。
同一布局的 layoutId 推荐固定不变——不要为刷新数据而累加 id 或版本；
先推布局建立绑定，之后的数据推送自然与设备一致。插件重启等导致设备端
绑定脱节时，注册 `ctx.on_layout_state` 回调拿到设备实际绑定的 layoutId，
与插件期望不符则重推布局强制同步（配合 `ctx.device_layout_id`）。

**3. 配置表单里改了参数，插件没反应**

插件必须注册 `ctx.on_card_config_change(callback)` 并在回调里重新读实例；
只注册不重读、或只在 `on_start` 读一次，都收不到新值。

**4. `ctx.get_image` 的图片放进卡片布局后设备上不显示**

`get_image` 返回 `data:` base64 URL，浏览器支持它，但设备端卡片渲染器
不接受 `data:` 图片 URL，明文 http 图片也会被系统 cleartext 策略拦截。
卡片里请用 Text 图标（emoji）替代小图，或使用设备端可达的 https 图片
地址；`get_image` 适合用在插件自己的 web 配置面板里。

**5. 场景里看不到我的 action**

确认 manifest `actions` 声明了该 id，且没有写 `internal: true`。该标志
表示「卡片事件专用」——场景配置不显示它，但仍可由卡片按钮事件触发；
凡是只搭配卡片使用、对场景无意义的 action 都应标上它。

**6. 插件在管理页显示 invalid**

按顺序检查：目录里有 `manifest.json`？JSON 能解析？根是 Object？`id` 格式
合法？`sdkVersion` 声明了？`mainFile` 指向的 `.py` 存在？

**7. 启用/禁用后再启用，插件没起来**

先看 `%TEMP%\ultra_plugin.log` 里线程 traceback，并检查 `on_start` 是否抛
异常（如引用了不存在的资源目录）；`%TEMP%\ultra_host.log` 可确认
`plugin.setEnabled` RPC 是否成功返回。

---

## 附：演示插件

配套演示插件 `com.sanytron.uws.plguindemo` 覆盖了本文绝大多数特性，建议对照
阅读（目录见 §2.3 安装位置）：

| 特性 | 对应内容 |
|---|---|
| 基础动作 / 多类型参数 | action `ping` / `timer.apply` |
| 运行时布局部署 | card `focus_timer`（manifest 不写 layout，插件启动时自行推送布局，之后每秒刷新数据） |
| 状态样式（stateStyles） | 全部卡片按钮的 `stateStyles.pressed`（§6.4） |
| 多级页面 / 数据驱动网格 | card `browser`（一级 4 宫格分类 + 二级 6 宫格站点，绑定内联进布局、切换单消息直达） |
| 事件按钮 / PC 浏览器联动 | browser.open_url 在插件所在 PC 上打开站点（event context 内联 url） |
| Text emoji 图标 | 全部卡片图标（设备端不支持 data:/http 图片，见 §15 坑 4） |
| 后台线程 / 推送自愈 | focus_timer 倒计时线程 / browser 布局重推（防 30762 丢失） |
| Web panel | Timer / AppLink 页签（`config.web: true`） |
| App 消息通道 | `on_app_message`（timer 远程控制）/ `ctx.send_app_message`（会话完成通知） |
| 数据持久化 | storage.py（`load_settings` / `save_settings` 封装） |
