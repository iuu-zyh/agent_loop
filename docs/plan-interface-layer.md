# 接口层改造计划：UI 可替换 · 工具即插即用

> 状态：计划（未实现）。调研证据基线见
> [`journal/2026-12-06-接口层架构调研/现状调研-双端耦合点.md`](journal/2026-12-06-接口层架构调研/现状调研-双端耦合点.md)。
> 分支 `feat/interface-layer`。本文是**方案与分期**，落地时每期另开 journal。

## 〇、目标与非目标

**目标**（用户定调）：把现有"各司其职"的双端架构升格为**接口层开放**——
第三方能①方便地**加入工具实现**、②方便地**自定义替换 UI**，即插即用。

**非目标**（本轮不做，避免范围蔓延）：
- 不开放 LLM 协议族（`llm/factory.PROTOCOLS` 保持封闭，已有热换芯机制够用）；
- 不做插件沙箱（成本不成比例，做"知情启用 + 失败隔离 + 日志留痕"）；
- 不推翻现有分层（桥/渲染/闸门/视图/协议翻译的唯一住所全部保留）；
- 不改桥的物理形态（仍是单条 WS 全双工）。

**一句话方针**：现状缺的不是重构，而是**三类注册表 + 两个加载入口 + 一份版本化契约**。
已有的接口雏形（`GameBridge` Protocol、`@renderer` 注册表、`SystemPrompt` 分层、
`tool_gate`/`on_step` 注入、`ws.register_*_handler`、`WsClient.UiEvent`/`SendRequest`、
`DramaGate` 挂起、`ModAbRes.PutRuntimePrefab`、`ToolPanel` 数据驱动）覆盖了约一半接缝，
改造是"把雏形升格为契约"，与仓库"单一来源、判据归核、契约测试钉死"的方法论同构。

## 一、总体结构（目标态）

```
┌─ Python 进程 ────────────────────────────┐   ┌─ C# 游戏进程 ──────────────────────┐
│ 装配层 server.py                          │   │ ModMain.Init                        │
│  ├ PluginLoader（用户目录，显式启用）      │   │  ├ ModPlugins（DLL，显式启用）       │
│  │   └ plugin.json + entry.py            │   │  │   └ IAgentLoopPlugin.Register(host)│
│  ├ ToolRegistry（唯一工具契约住所）        │   │  ├ ToolRegistry（IToolExecutor）     │
│  │   ├ 内置 10（schemas.py 包成 spec）    │   │  │   ├ 内置 10（*Tool.cs 适配器）     │
│  │   └ 插件 spec（schema/kind/钩子/渲染） │   │  │   └ 插件 executor                 │
│  ├ RoutingGameBridge                      │   │  ├ UiRegistry（面板描述符+入口路由） │
│  │   ├ 本地 executor → 直接执行           │   │  ├ UiEventRouter（事件→handler）     │
│  │   └ 游戏工具 → WS call_tool ──────────┼───┼─►│  └ ModAbRes（内置+用户皮肤覆盖）   │
│  └ SystemPrompt/ChatHub（消费派生视图）    │   │                                     │
└──────────────────────────────────────────┘   └─────────────────────────────────────┘
        工具表/hash 经 world_hello 对账（protocol_version + registry digest）
```

三条开放路径，按成本从低到高：
1. **换肤级 UI 替换**（零代码）：用户皮肤 AB 覆盖目录 → 路径契约不变，Presenter 零感知。
2. **纯 Python 工具 / 组合工具**（零 C# 编译）：插件 spec 带本地 executor，
   或编排现有内置 C# 工具（经 bridge）——覆盖大量"加能力"场景。
3. **游戏工具 / 代码级 UI 插件**（需 C# 编译）：DLL 经 ModPlugins 加载，注册 executor/面板。

## 二、工具接口层

### 2.1 Python：ToolRegistry（收编散落清单）

新增 `tools/registry.py`，`ToolSpec` 为唯一契约单元：

| 字段 | 含义 | 收编的现状 |
|---|---|---|
| `name` | 工具名（插件强制 `x_` 前缀，避与内置冲突） | schemas._ALL_MAP |
| `schema` | OpenAI function schema | schemas.py（仍是内置契约住所） |
| `kind` | `readonly` / `action`（**必填**，驱动忙碌闸） | READONLY_TOOLS/ACTION_TOOLS |
| `person_args` | `{arg: id_key}` 指人参数映射 | unit_refs.PERSON_ARGS |
| `renderer` | 可选渲染函数（缺省回退 JSON） | text_render._RENDERERS |
| `catalog` | 可选侧边栏条目（缺省进 UNLISTED 豁免） | catalog.GROUPS |
| `room_policy` | 群聊策略：`direct`/`proposal`/`block`（action 默认 block） | room_flow.judge_proposal 特判 |
| `battle_policy` | 战斗处置提示：`pass`/`queue`/`reject_ops`（C# 消费） | BattleFlowCore.Grade |
| `post_execute` | 可选落定钩子 `(agent,args,res)` | _settle_mail / movement 置脏 |
| `executor` | 可选本地执行器 `(ctx,args)->res`（无则走 C#） | 新增（纯 Python/组合工具） |
| `mock` | 可选脱机桩 | StubGameBridge if-name 链 |

- `TOOL_ORDER` / `READONLY_TOOLS` / `ACTION_TOOLS` / `PERSON_ARGS` / `ALL_TOOL_SCHEMAS`
  改为**注册表的派生视图**（保留原导出名，迁移期现有代码与测试零改动）。
- 内置 10 工具在装配期由 schemas.py 包成 spec 注册；`@renderer` 装饰器改为向注册表登记
  （保留装饰器写法）。`_settle_mail`/movement 特判收编为内置 spec 的 `post_execute`。
- `RoutingGameBridge`（实现 `GameBridge` Protocol，包 WsGameBridge）：
  `call_tool` 先查本地 executor，命中直接执行（不进桥），否则透传 WS。
  **DialogueAgent 零改动**（分层分权：它只认 GameBridge 接口）。
- 群聊闸门：`judge_proposal` 表外工具不再默认 pass，改读 `spec.room_policy`
  （action 未声明 = block，回一句"这个动作在群聊里暂不支持"）。

### 2.2 C#：ToolRegistry + IToolExecutor（收编 switch 与白名单）

新增 `csharp/tools/ToolRegistry.cs`：

```csharp
public interface IToolExecutor {
    string Name { get; }
    ToolKind Kind { get; }                 // Readonly / Action
    JObject Execute(JObject args);         // 复用 ToolResult.Ok/Fail 信封
    string Describe(JObject args);         // 人话动词（排队/通知用）
    BattlePolicy Battle { get; }           // Pass / Queue / RejectOps
}
```

- `ToolExecutor.Execute` 的 `switch` → 注册表查找；内置 10 各加一个薄适配器
  （**逻辑不搬**，*Tool.cs 原样保留）。`_ToolHome`/`DescribeLayout` 改为读注册表。
- `IsActionTool` / `DescribeAction` / `BattleFlowCore.Grade` 改读 spec 元数据；
  **未注册/插件 action 工具默认最保守**（忙碌/战斗时 queue 或 reject，绝不直通）。
- 挂起机制 `DramaGate` + `{__pending__}` 帧**与工具名无关，插件直接复用**。
- 插件确认窗：**共用一个通用 dramaId 段**（取 ModIds 预留区 +220~+229——
  分段总表 +210~+989 为"预留新工具，登记后使用"，+210 已被 NPC 观战忙键占用，
  +220 空闲；落地时经编辑器导出 ModExcel 条目并登记进分段总表），正文/按钮文案由工具
  运行时经 `ShowDramaService.ShowConfirm` 传入。**插件不得自带新 dramaId 段**
  （ModExcel 必须编辑器导出，手写炸启动——硬墙，见调研§五.5）。
  同一时刻只允许一个挂起交互（DramaGate 模态语义），通用段天然满足。

### 2.3 双端对账（防"模型能调但没人接"）

- `world_hello` 增 `protocol_version` + 两端工具注册摘要（name+kind+schema hash）。
- Python 启动比对：内置必须成对；插件游戏工具若 C# 未注册同名 executor →
  该工具调用 fail-fast 回"插件工具两端不成对"，**不静默 unknown tool**。
- 契约测试升级（关键）：`test_dispatch_matches_tool_order` 从"锁 switch 字面"改为
  "锁**内置注册顺序 == TOOL_ORDER** + 注册表分发覆盖全集"；新增"派生视图一致性"契约
  （person_args/renderer/catalog/kind 单一来源）。每条做变异验证（DEV_RULES §二）。
  `test_mailbox.py` 的 `len(TOOL_ORDER)==10` 改为"内置 10 + 插件另计"。

## 三、UI 接口层

### 3.1 换肤级替换（零代码，最先落地）

- 现状路径契约（`*PanelRefs`）+ AB 管线**今天已支持换肤**，缺的是对外文档与覆盖入口。
- 新增用户皮肤覆盖目录 `~/.agent_loop/ui_skins/<panel>/<name>.ab`：
  `ModAbRes.PreloadAll` 内置注入**之后**再载用户皮肤，同 key 覆盖（工坊更新不动用户目录）。
- 约束文档化：节点名/层级 = 契约（`MissingCritical` 7 必填节点），美化随意、改名即拒装配。
- 产出 `docs/features/ui-skin-api.md`（契约节点清单 + 打包步骤 + 校验自检）。

### 3.2 代码级替换/扩展（C# 插件）

- `UiRegistry`：面板 id → 描述符 `{prefabKey, opener, refsContract, criticalNodes}`。
  内置三面板注册；`ChatLauncher`/`ConfigPanelOpener`/`ContactPanelOpener` 降为**薄路由**
  （查注册表，默认内置）。替换 = 插件注册同 id 描述符；扩展 = 新 id + 入口按钮。
- 新面板走 `ModAbRes.PutRuntimePrefab` + `g.ui.OpenUI`（**NoticePanel 已验证此路**，
  零 AB 打包）；插件 MonoBehaviour 运行期懒注册（IL2CPP 铁律），**不鼓励继承 UIBase**。
- `UiEventRouter`：`ChatPresenter` 的 8 事件 switch → 注册表；未知事件路由到插件 handler，
  无 handler 则 log-once（不每帧刷屏）。Python `send_event` 事件名本就开放，堵点只在消费端。
- `ToolPanel` 侧边栏**已完全数据驱动**（list_tools）：插件工具进 catalog 即自动出现，零 C# 改动。

### 3.3 配置/提示词扩展（受控口）

- `config_store`：开 `plugins.<id>.*` 块，类型由 manifest 声明、白名单校验；
  hot/restart 由插件声明（默认 restart，走现有 shutdown→Relaunch 编排）。
- `prompt_files`：开 `plugins/<id>/` 分组（可编辑文本，**不进 _SECTION_MAP**）；
  插件提示词内容经 spec 注册的 SystemPrompt agent 层段注入（order 在 tool_usage 之后）。
- 配置面板插件区：数据驱动渲染（仿 ToolPanel），二期再做。

## 四、插件加载与安全

### 4.1 目录与清单

```
~/.agent_loop/plugins/<plugin_id>/
  plugin.json     # id, version, api_version, entry, tools[], ui[], config_schema, enabled
  entry.py        # Python：register(host) → 注册 ToolSpec / 钩子
  plugin.dll      # C#（可选）：IAgentLoopPlugin.Register(IPluginHost)
  ui_skins/…      # 可选皮肤 AB
```

- **显式启用**：`config.plugins.enabled = [id,…]`，未列出不加载（知情同意）。
- **失败隔离**：单插件加载/执行异常 → log + 跳过，绝不拖垮主链路（每处 try/catch）。
- **留痕**：加载日志打 id/version/path/sha256；`--selftest` 列出已启用插件。
- **API 版本**：`PluginApiVersion` 常量，manifest 声明兼容范围，不符拒载 + log。
- **安全明示**：插件 = 任意代码，Python 插件与 exe 同进程（能读 config 的 API Key），
  C# 插件在游戏进程。文档写明"信任级别等同 mod 本体"，不做沙箱。

### 4.2 打包形态约束（必须实测）

- 插件**永不进包**（pack_release 白名单不动）；只从用户目录运行时加载。
- Python 插件只能 import 标准库 + exe 已 bundled 的模块 + 自带 vendored 纯 Python 依赖
  （无 pip）。**Nuitka/PyInstaller 两档各实测一次外部 .py 动态 import**（Phase 3 验证项）。
- C# 插件编译需游戏 interop 引用：提供 csproj 模板 + 定位脚本（指向用户自己的
  `MelonLoader/Managed`，**不再分发游戏 DLL**，许可合规）。Assembly.LoadFrom 可行性
  有神识传音先例（ui-interception-spec §11：从字节 Assembly.Load + 反射 Init），Phase 4 实测。

### 4.3 前缀缓存铁律

工具表进 request/header hash，**会话中途不增删工具表**（dialogue_agent.py:1706 注释）。
插件注册只在装配期；启用/停用插件 = 重启 Python（现有编排）/ 重启游戏（C#）。

## 五、分期（每期独立可验证，一功能一分支一提交）

| 期 | 内容 | 验证 | 真机 |
|---|---|---|---|
| 0 | 调研 + 本方案 | 文档链接校验 | 否 |
| 1 | Python ToolRegistry 收编（内置，零行为变化）+ 派生视图 + 契约测试升级 | 现有测试全绿（升级后）+ 变异验证 | 否（纯逻辑）+ 打包冒烟 |
| 2 | C# ToolRegistry/IToolExecutor 收编 + 元数据驱动闸门 | C# 测试 + 契约升级 | 是（10 内置 `[Tool]→home` 落点不变） |
| 3 | Python 插件加载 + 本地/组合工具 + 样例插件（x_dice 只读 / x_note 动作） | 插件契约 fixture + 两档打包 import 实测 | 是（启用样例→侧边栏可见→调用成功） |
| 4 | C# ModPlugins 宿主 + IPluginHost + 通用确认段 + 样例游戏工具 | 加载/版本/隔离测试 | 是（DLL 加载→工具成对→确认窗） |
| 5 | UI 开放：皮肤覆盖目录 + UiRegistry + UiEventRouter + 样例 | 皮肤契约 + 面板路由测试 | 是（换肤生效/插件面板开窗） |
| 6 | 配置/提示词扩展 + 开发者指南 + examples 整理 | 配置白名单/提示词分组测试 | 是（插件配置热生效） |

**先做 1→2→3 的理由**：工具层是用户第一诉求，且 Python 侧（Phase 1/3）零 C# 编译门槛、
收益最快；C# 注册表（Phase 2）是游戏工具插件的前置；UI（Phase 5）依赖事件路由与面板注册表，
放后面但换肤级（3.1）可提前独立交付。

## 六、风险与未决

1. **C# 插件编译门槛**：需用户自备游戏 interop 引用（许可不允许再分发）。
   缓解：csproj 模板 + 定位脚本 + 文档；**组合工具模式**（Python 编排内置 C# 工具）
   让多数"加能力"场景无需编译 C#。
2. **Nuitka 外部 import**：理论可行，必须两档实测（Phase 3 硬验证项，不实测不写护栏）。
3. **群聊/战斗闸对插件 action 的默认处置**：取最保守（block/queue），可能误伤合法插件——
   由 spec 显式声明放开，文档给样例。
4. **契约测试升级的回归面**：`test_tool_contract_consistency` 等被多处引用，
   升级须保持"防死参数/防隐藏参数/防渲染读空键"三条原判据不丢，只换锚点（switch→注册表）。
5. **皮肤覆盖与工坊更新**：用户目录覆盖优先，但路径契约随版本演进可能变——
   皮肤 manifest 声明 `contract_version`，不符告警不静默。

## 七、与现有规范的衔接

- 判据归核：注册表/派生视图/闸门判据均为纯逻辑，进 `*Core`/纯函数，可单测（DEV_RULES §一.②）。
- 契约测试 + 变异验证：每条"别退回去"的结论配断言并验红（§二）。
- 注释写"为什么"：收编特判时保留原注释里的事故指针（§五）。
- 文档：落地后结论升格 `docs/features/plugin-api.md` / `ui-skin-api.md`，过程进 archive（§一.⑤）。
- 收尾按 §十二 16 项清单；本文是计划，实现前不写"现状"护栏。