# Unity MCP 通用接入（任何 MCP 客户端都能用）

> 结论先说：**这不是 DSH 专属的 MCP**。服务端是一个标准的 Streamable HTTP MCP 端点
> `http://127.0.0.1:8090/mcp`，由 Unity 编辑器里的 `com.coplaydev.unity-mcp` 插件启动；
> DSH 里那套只是**一个客户端插件**（`~/.dsh/plugins/unity-mcp/`），负责连到同一个 URL。
> 其他 agent 只要在自己的 MCP 配置里加这个 URL 就能用。

## 一、链路（三个角色，别混淆）

```
MCP 客户端（DSH / Codex / OpenCode / Claude Code / …）
        │  MCP over Streamable HTTP
        ▼
mcp-for-unity server（Windows，监听 127.0.0.1:8090）
        │  WebSocket（Unity 插件主动连入）
        ▲  ws://127.0.0.1:8090/hub/plugin
Unity Editor 2020.3.9f1（工程 ResBuildABProject）
```

- **服务端**：`uvx --prerelease explicit --from "mcpforunityserver>=0.0.0a0" mcp-for-unity
  --transport http --http-url http://127.0.0.1:8090 --project-scoped-tools ...`，
  由 Unity 插件（`Window > MCP for Unity`）启动/管理，pidfile 在
  `ResBuildABProject/Library/MCPForUnity/RunState/mcp_http_8090.pid`，
  日志 `ResBuildABProject/Library/MCPForUnity/Logs/server-launch-8090.log`。
- **DSH**：`~/.dsh/plugins/unity-mcp/cordis.patch.yml` 只有一条
  `transport: streamable-http / url: http://127.0.0.1:8090/mcp` 的客户端配置，
  **不拥有服务端进程**。DSH 不开，服务端也可以继续在（或由 Unity 管理）。
- **2020.3 魔改版限制**：Unity 插件是 WebSocket 客户端，**服务端必须是 HTTP 传输**
  （`--transport stdio` 不监听端口，Unity 连不上）。详见
  `Packages/com.coplaydev.unity-mcp/UNITY_2020.3_BACKPORT.md` §五。
- 服务端支持**多条并发 MCP session**（实测同时 initialize 两条不互相踢），
  所以多个 agent 可以共用；但同一时间改同一个 Unity 场景/预制件仍要自己协调。

## 二、前置条件（先确认这两条）

1. **Unity 编辑器开着**，并且打开了 `ResBuildABProject` 工程。
2. Unity 里 `Window > MCP for Unity` 显示已连接（Server 有响应；Bridge 为 Running/Connected）。
   - 服务端没起来时：该窗口点 **Start Server**（或 Advanced Settings 里打开
     **Auto-Start Server on Editor Load**，以后开 Unity 自动起）。
   - 先用 `curl` 看健康检查：

     ```bash
     curl -s http://127.0.0.1:8090/health
     # {"status":"healthy","timestamp":...,"version":"10.3.0","message":"MCP for Unity server is running"}
     ```

   - ⚠️ 只要 Unity 编辑器没开（或没连上），服务端即使还活着，所有工具调用都会返回
     `Unity session not available; please retry`（`reason: no_unity_session`）。
     这不是 MCP 配置错，是 Unity 侧没连上。

## 三、验证端点是否可用（不依赖任何 agent）

在仓库根目录跑 `python3 scripts/dev/unity_mcp_probe.py` 即可（只做 initialize + tools/list）。
核心逻辑就是：

```python
import json, urllib.request

URL = "http://127.0.0.1:8090/mcp"

def post(payload, sid=None):
    h = {"Content-Type": "application/json",
         "Accept": "application/json, text/event-stream"}
    if sid:
        h["mcp-session-id"] = sid
    req = urllib.request.Request(
        URL, data=json.dumps(payload).encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.headers.get("mcp-session-id"), r.read().decode()

sid, _ = post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2024-11-05", "capabilities": {},
    "clientInfo": {"name": "probe", "version": "1"}}})
post({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
_, body = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sid)
for line in body.splitlines():
    if line.startswith("data:"):
        d = json.loads(line[5:])
        print("tools:", [t["name"] for t in d.get("result", {}).get("tools", [])])
```

正常会看到 33 个工具左右：`refresh_unity`、`read_console`、`manage_gameobject`、
`manage_components`、`manage_asset`、`manage_prefabs`、`manage_scene`、`execute_menu_item`、
`manage_editor`、`find_gameobjects` 等（以 Unity 侧实际注册为准）。

## 四、各 agent 的配置方式（都指向同一个 URL）

### 1) DSH（已经配好）

`~/.dsh/plugins/unity-mcp/cordis.patch.yml`：

```yaml
- insert:
    - id: unity-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: unity
        transport: streamable-http
        url: http://127.0.0.1:8090/mcp
        toolCallTimeoutMs: 120000
        startupTimeoutMs: 60000
        failOnStartupError: false
        reconnect:
          enabled: true
          initialDelayMs: 1000
          maxDelayMs: 30000
```

（该插件在 `~/.dsh/profiles/web/package.json` 里以 `link:/home/zyh/.dsh/plugins/unity-mcp` 引用，
所以本机 DSH web 自动加载。）

### 2) Codex CLI（`~/.codex/config.toml`，本机已配好）

一条命令（已验证生成正确配置）：

```bash
codex mcp add unityMCP --url http://127.0.0.1:8090/mcp
```

生成的 `~/.codex/config.toml`：

```toml
[mcp_servers.unityMCP]
url = "http://127.0.0.1:8090/mcp"
```

查看：`codex mcp list`。如果某个旧版 Codex 不认 HTTP MCP，按 Unity 插件自己的配置器
（`Editor/Helpers/CodexConfigHelper.cs`）补：

```toml
[features]
rmcp_client = true
```

### 3) OpenCode（`~/.config/opencode/opencode.jsonc` 或 `opencode.json`）

在 `mcp` 对象里加一项（保留已有的 `wandb`）：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "unityMCP": {
      "type": "remote",
      "url": "http://127.0.0.1:8090/mcp",
      "enabled": true
    }
  }
}
```

Unity 窗口的 Client Configuration 里选 OpenCode 点 Configure 也会写入同样的条目。

### 4) Claude Code（`~/.claude.json` 或项目 `.mcp.json`）

```bash
claude mcp add --transport http unityMCP http://127.0.0.1:8090/mcp
```

项目级 `.mcp.json`：

```json
{
  "mcpServers": {
    "unityMCP": { "type": "http", "url": "http://127.0.0.1:8090/mcp" }
  }
}
```

### 5) Cursor / VS Code / 其他支持 Streamable HTTP 的客户端

Cursor（`.cursor/mcp.json`）：

```json
{ "mcpServers": { "unityMCP": { "url": "http://127.0.0.1:8090/mcp" } } }
```

VS Code（`.vscode/mcp.json`）：

```json
{ "servers": { "unityMCP": { "type": "http", "url": "http://127.0.0.1:8090/mcp" } } }
```

### 6) 只支持 stdio 的客户端（没有原生 HTTP 支持时）

用 `mcp-remote` 做桥（需要 node/npx，本机有 Node 24；下载需要网络/代理）：

```json
{
  "mcpServers": {
    "unityMCP": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://127.0.0.1:8090/mcp"]
    }
  }
}
```

> 不要用 `mcp-for-unity --transport stdio` 直接连 Unity 2020.3 插件 —— 该模式不监听端口，
> Unity 的 WebSocket 桥没有落点（见上）。

## 五、WSL / 远程

- 本机是 WSL2，Unity 和 mcp-for-unity 跑在 Windows 侧；WSL 里访问
  `http://127.0.0.1:8090/mcp` 实测可用（WSL2 localhost 转发）。
- 如果换环境/localhost 转发失效，把 URL 换成 Windows 主机在 WSL 网卡上的 IP，
  并确保服务端用 `--http-host 0.0.0.0` 启动（Unity 窗口的 Advanced Settings 里可改 URL/绑定）。
- 服务端默认只绑 `127.0.0.1`、无鉴权；**不要直接暴露到局域网**。需要远程访问时，
  用服务端的 remote-hosted / API key 选项，或在 SSH 隧道里转发 8090。

## 六、手动起服务（不依赖 Unity 自动启动）

不推荐日常这么干（Unity 会自动管理），但 Unity 插件异常时可以手动跑同一份包：

```bat
%USERPROFILE%\.local\bin\uvx.exe --prerelease explicit --from "mcpforunityserver>=0.0.0a0" ^
  mcp-for-unity --transport http --http-url http://127.0.0.1:8090 --project-scoped-tools
```

然后到 Unity 的 `Window > MCP for Unity` 点 Connect（或让 Auto-Start 复用已存在的
8090 服务）。注意：两个进程抢 8090 会失败，先确认端口空闲。

## 七、常见问题

| 现象 | 原因 / 处理 |
|---|---|
| `Unity session not available; please retry`（`no_unity_session`） | Unity 编辑器没开或 `Window > MCP for Unity` 没连上；开 Unity → 确认窗口 Connected → 重试 |
| 连不上 `127.0.0.1:8090` | 服务端没起：Unity 窗口点 Start Server，或看 `Library/MCPForUnity/Logs/server-launch-8090.log` |
| `Port 8090` 被占用 | 已有旧服务在跑（正常复用）；别重复启动第三个 |
| 工具列表是空的 / 只有部分工具 | 服务端健康但 Unity 桥未注册；在 Unity 窗口确认 Bridge 状态，或看日志里的 `Plugin registered` |
| Codex 不识别 HTTP MCP | 加 `[features] rmcp_client = true`；确认 `codex mcp list` 中 enabled |
| 想改 `--project-scoped-tools` / 端口 / 绑定地址 | Unity 窗口 `Window > MCP for Unity` 的 Advanced/Connection 设置，改完重启服务 |

## 八、本仓库常用调用（可选）

一旦客户端连上，常用工具名（与 Unity 插件版本相关）：
`refresh_unity`、`read_console`、`execute_menu_item`（菜单
`游戏工具/更新/更新AB(自包含)`）、`manage_gameobject`、`manage_components`、
`manage_prefabs`、`manage_asset`、`manage_scene`、`find_gameobjects`、`manage_editor`。
具体参数以 `tools/list` 返回的 schema 为准。


## 九、用 Unity MCP 给「搭好的 UI」截图看效果（操作步骤）

### 先记住一个坑

`manage_camera(action="screenshot", capture_source="scene_view")` 只截 **Scene View 视口**——
它不渲染 Screen Space Overlay 的 UGUI（实测截图里只有深灰网格）。预制件/面板的
Image/Text 都不会出现在那张图里。所以看 UI 效果**不要**靠它，走下面两条路之一：

1. **静态预览菜单**（推荐，`Assets/Editor/UiPreview/` 里的 Editor 脚本）；
2. **游戏内实机**（Runtime，进游戏后开窗截图）。

### 路线 A：静态预览菜单（不改资产、不需要进游戏）

`ResBuildABProject/Assets/Editor/UiPreview/` 里已有 5 个 `MenuItem`，都是把预制件实例化到
Screen Space - Camera 临时 Canvas → 激活要看的节点/填假数据 → 相机渲染到 RenderTexture → 存 PNG
到 `Assets/Screenshots/`：

| 菜单（Unity 顶部 `游戏工具 → 预览 → …`） | 输出文件 |
|---|---|
| `渲染须知两页` | `Assets/Screenshots/UINoticeAi_guide.png` |
| `渲染须知更新公告` | `Assets/Screenshots/UINoticeAi_updates.png` |
| `渲染对话窗-工具侧边栏` | `Assets/Screenshots/UIChatAi_ToolPanel.png` |
| `渲染对话窗-编辑面板` | `Assets/Screenshots/UIChatAi_EditPanel.png` |
| `渲染对话窗-全貌` | `Assets/Screenshots/UIChatAi_All.png` |

**操作步骤（通过 Unity MCP，别的 agent 可直接照抄）：**

1. 确认 Unity 开着且已连上 MCP：

   ```bash
   curl -s http://127.0.0.1:8090/health
   python3 scripts/dev/unity_mcp_probe.py   # 能列出工具就说明端点与 Unity 桥都正常
   ```

2. 如果改过 `csharp/UI/` 里的预览副本依赖（`UiKit.cs`、`ChatUiBuilder.cs`、
   `NoticeCards.cs`、`Theme.cs`、`NoticeCore.cs`、`NoticeContentCore.cs`、`BubbleTextCore.cs`），
   先同步副本并让 Unity 重新编译：

   ```bash
   python3 scripts/dev/sync_ui_preview.py
   ```

   然后 MCP 调 `refresh_unity`：`{"mode":"force","scope":"all","compile":"request","wait_for_ready":true}`
   （或直接等 Unity 自动编译），再 `read_console {"action":"get","types":["error"],"count":20}` 确认 0 error。

3. 触发预览菜单（MCP `execute_menu_item`，参数名是 `menu_path`）：

   ```json
   {"menu_path": "游戏工具/预览/渲染对话窗-工具侧边栏"}
   ```

   一次只跑一个菜单；要全貌就跑 `渲染对话窗-全貌`。

4. 等 2~5 秒看结果（两种确认方式任意一种）：

   ```json
   {"name": "read_console", "arguments": {"action": "get", "types": ["log"], "count": 20}}
   ```

   日志里应出现 `[UiChatPrefabPreview] rendered Assets/Screenshots/UIChatAi_ToolPanel.png`
   （须知是 `[UiPrefabPreview] rendered ...`）。

   文件落在 Windows 侧工程下，WSL 路径：
   `/mnt/e/SteamLibrary/steamapps/common/鬼谷八荒/Mod/modFQA/资源修改教程/ResBuildABProject/Assets/Screenshots/`

5. 直接打开那张 PNG 看（`read_image` / 看图工具），对照节点树检查排版。

**验证过的实际调用**（12-18）：`execute_menu_item {"menu_path":"游戏工具/预览/渲染对话窗-工具侧边栏"}`
→ 日志 `[UiChatPrefabPreview] rendered Assets/Screenshots/UIChatAi_ToolPanel.png`，
文件已刷新；同一环境跑 `manage_camera screenshot(scope=scene_view)` 只得到网格，证实它不适用于 UGUI。

### 路线 B：新增一种预览（换节点/换状态/换假数据）

在 `Assets/Editor/UiPreview/UiChatPrefabPreview.cs`（或 `UiPrefabPreview.cs`）里照着写一个
`static` 方法并挂 `[MenuItem("游戏工具/预览/xxx")]`：

```csharp
[MenuItem("游戏工具/预览/渲染对话窗-我的新状态")]
public static void RenderMyState() { Render("UIChatAi_MyState.png", bg => { /* 改状态/填数据 */ }); }
```

`Render(...)` 已封装：
- 新建空场景 → 建正交 `Camera`（`cullingMask = 1 << 5`，即 UI 层）→ Screen Space - Camera 临时 Canvas；
- `Instantiate(UIChatAi.prefab)` → 把 BG 拉满 1200×800 → 把所有子物体 `layer = 5`；
- 调你的 `state(bg)`（`SetActive(true)` 面板、改标题/文案、从 `Templates/Row` 克隆几行填假数据）；
- `Canvas.ForceUpdateCanvases()` + `LayoutRebuilder.ForceRebuildLayoutImmediate`；
- `cam.Render()` 到 RenderTexture → `File.WriteAllBytes` 存 PNG。
**不改预制件、不保存场景**（所以不会出现"为了截图把临时 SetActive 写回资产"的事故）。

改完 Editor 脚本后要等 Unity 编译完（可 `refresh_unity` + `read_console` 看 0 error），菜单才刷新。

### 路线 C：编辑器里 Play 模式下的 UGUI 截图（可选）

如果是在 **Unity 编辑器里 Play** 某个带 Canvas 的测试场景，`manage_camera` 也能截到 UGUI：
- 不指定 `camera` 时才走 ScreenCapture 合成路径（能带上 Screen Space - Overlay 画布）；
  指定某个 `camera` 的直出**不含** Overlay UI。
- `capture_source` 用默认的 `game_view`；`scene_view` 不渲染 UI，别用。
- 调用：`manage_camera({"action":"screenshot","include_image":true,"max_resolution":1600})`，
  文件落在 `Assets/Screenshots/`，响应里同时有 `data.path` 与 `imageBase64`。

> 注意：**真正跑 mod 的游戏进程不在 Unity 编辑器里**，MCP 连的是编辑器（ResBuildABProject 工程），
> 所以给「游戏里实际运行的面板」截图只能用外部截图工具/游戏截屏快捷键，MCP 的截图只覆盖编辑器里的
> 预览渲染（路线 A/B）或编辑器 Play 模式（路线 C）。

### 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 截图只有网格/线框 | 用了 `capture_source=scene_view`；UGUI 不参与 Scene View 渲染 → 改走路线 A 的预览菜单 |
| `execute_menu_item` 返回 success 但文件没更新 | 菜单名拼错（中文路径要逐字一致）或脚本编译失败；看 `read_console` 的 error 与 `[Ui*Preview]` 日志 |
| 预览图里面板位置/尺寸不对 | 预览脚本把 BG 拉满 1200×800 并依赖预制件里的锚点；先确认预制件里该节点几何正确 |
| 改完代码预览没变 | 忘了 `sync_ui_preview.py`（副本没同步）或 Unity 还没编译完（`refresh_unity`） |
