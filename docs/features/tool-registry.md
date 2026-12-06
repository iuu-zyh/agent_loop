# 工具注册表（接口层 · 第一期）—— 实现现状

> **一句话**：一个工具的全部接线点收敛成一份 `ToolSpec`，注册进 `tools/registry.py` 的
> 注册表；各消费方改读注册表。**新增扩展工具只需注册一份 spec，按 kind 自动接好全部闸门**，
> 不必再手改 schemas/unit_refs/catalog/text_render/room_flow/dialogue_agent/bridge 十几处。
>
> 调研与方案：[`../plan-interface-layer.md`](../plan-interface-layer.md)、
> [`../journal/2026-12-06-接口层架构调研/现状调研-双端耦合点.md`](../journal/2026-12-06-接口层架构调研/现状调研-双端耦合点.md)。
> 本期是方案 Phase 1（Python 侧收编），分支 `feat/tool-registry`。

## 0. 它是什么 / 不是什么

| 是 | 不是 |
|---|---|
| 内置 10 工具的**聚合视图**（schema/指人表/目录/渲染器仍住在原文件） | 第二份真相（注册表不复制契约，只引用同一对象） |
| 扩展工具的**单一注册入口**（一份 spec 自动接线） | 插件加载器（从用户目录发现/加载插件是 Phase 3） |
| 按 `kind` 驱动闸门（忙碌/群聊）的策略来源 | C# 侧执行注册表（那是 Phase 2） |

## 1. 结构

```
tools/registry.py      纯核：ToolSpec + ToolRegistry（零项目依赖，可独立单测）
tools/builtin_tools.py 聚合：从 schemas/unit_refs/catalog/text_render 拼内置 10 份 spec
                       并把两个散落特判收编为钩子（movement 置脏 / chuan_hua 投递）
```

`ToolSpec` 字段（一个工具的接线点）：

| 字段 | 消费方 | 内置来源 |
|---|---|---|
| `name` / `schema` | system_prompt 工具表、schemas.shape_error 结构校验 | schemas._ALL_MAP |
| `kind`（readonly/action） | dialogue_agent 忙碌闸（`REGISTRY.action_tools()`） | schemas.READONLY_TOOLS |
| `person_args` | dialogue_agent 身份注入、保留键抹除 | unit_refs.PERSON_ARGS |
| `renderer` | text_render.render（缺失回退 JSON） | text_render._RENDERERS |
| `catalog` / `unlisted_reason` | catalog.payload/rows/coverage（侧边栏） | catalog.GROUPS/UNLISTED |
| `room_policy`（direct/block/proposal） | room_flow.judge_proposal 群聊闸 | 四类提案工具=proposal，其余=direct |
| `executor` | bridge.RoutingGameBridge（本地执行，无需 C#） | 内置无（一律走 C#） |
| `settle` / `post_execute` | dialogue_agent 落定钩子（harvest 前 / 日志后） | social_relation / movement |

## 2. 消费方接线（改读注册表，内置返回值逐字不变）

- `agent/system_prompt.py`：工具表与排序经 `REGISTRY.all_schemas()` / `tool_order()`。
- `agent/dialogue_agent.py`：忙碌闸 `name in REGISTRY.action_tools()`；身份注入/保留键
  传 `REGISTRY.person_args()` / `reserved_arg_keys()`；落定特判改读 `settle`/`post_execute` 钩子。
- `tools/schemas.py`：`get_tool_by_name`/`shape_error` 注册表感知；新增 `register_extension(spec)`。
- `tools/unit_refs.py`：`inject_ids`/`strip_reserved_args` 接受可选表参数（**模块仍零依赖**，
  表由 dialogue_agent 喂入）。
- `tools/text_render.py`：`render` 内置走 `_RENDERERS`，扩展回退查注册表。
- `tools/catalog.py`：`payload`/`rows` 追加扩展条目（「扩展」分组）；`coverage_problems`
  纳入扩展的 catalog/unlisted_reason。
- `room/room_flow.py`：`judge_proposal` 内置四类逻辑不动；末尾未知工具按 `room_policy` 处置。
- `transport/bridge.py`：新增 `RoutingGameBridge`（本地 executor 优先，其余透传内层桥）；
  `scripts/server.py` 装配 `RoutingGameBridge(WsGameBridge(ws))`。

## 3. 两条铁律

1. **内置零行为变化**：内置 spec 每个字段从既有数据派生，schema/渲染器是**同一对象**（非复制）。
   全量测试 2436 通过验证（唯一失败是 exe 未重新打包的 staleness 检查，与代码无关）。
2. **扩展默认保守**：动作类扩展工具未声明 `room_policy` 时默认 **block**（绝不绕过同意改世界）；
   忙碌闸按 kind 自动拦。`room_policy=None` 表示未声明（按 kind 取默认），显式 `direct` 才放开。

## 4. 新增一个扩展工具（示例）

```python
from agent_loop.tools.registry import REGISTRY, ToolSpec, READONLY
from agent_loop.tools.schemas import register_extension

schema = {"type": "function", "function": {"name": "x_dice", "description": "掷骰子",
    "parameters": {"type": "object", "properties": {"sides": {"type": "integer"}},
                   "required": [], "additionalProperties": False}}}
register_extension(ToolSpec(
    name="x_dice", schema=schema, kind=READONLY,
    renderer=lambda args, data: f"掷{data['sides']}面骰得{data['roll']}点。",
    executor=lambda ctx, args: {"success": True, "data": {"sides": args.get("sides", 6), "roll": 3}},
    catalog=({"key": "dice", "title": "掷个骰子", "sub": "x_dice", "mode": "send",
              "say": "掷个骰子助助兴。", "tool": "x_dice", "arg": "", "argval": "", "fills": ""},),
))
```

这一份 spec 自动接好：模型工具表、结构校验、忙碌闸（只读放行）、群聊闸（direct）、
渲染、侧边栏、本地执行路由。**无需 C#**（纯 Python/组合工具）；要碰游戏世界的工具仍需
C# 执行器（Phase 2/4）。

## 5. 测试与变异验证

- `tests/test_tool_registry.py`：接线点契约（内置零变化 + 扩展自动接线 + 穿越真实回合各闸门）。
- `scripts/dev/mutate_check_tool_registry.py`：12 条变异逐个回退接线点，对应测试必须变红
  （12/12 捕获）。**判据是行为不是源码字面量**——锁字面量的旧断言已替换。

## 6. C# 侧注册表（接口层二期，feat/tool-registry）

C# 侧同构落地：一个碰游戏世界的扩展工具 = **实现 `IToolExecutor` + 注册一份 `ToolMeta`**，
分发/忙碌闸/战斗闸/完成开窗全部改读注册表，不必再改硬编码清单。

```
csharp/tools/ToolRegistryCore.cs  纯核（零 Unity/Newtonsoft）：ToolMeta + ToolRegistryCore
                                  + ToolVerdict 枚举 + RegisterBuiltinMeta（内置元数据）
csharp/tools/ToolRegistry.cs      接线层：IToolExecutor + DelegateExecutor + 内置执行器注册
```

`ToolMeta` 字段 → 消费方：

| 字段 | 消费方 |
|---|---|
| `Kind`（Readonly/Action） | `ActionWatcher.IsActionTool`（完成开窗）、忙碌闸 |
| `Battle`（Pass/Queue/RejectOps）+ `RejectOps`/`PassOps` | `BattleFlowCore.Grade` 表外工具处置 |
| `QueueWhenBusy` | `ToolExecutor.IsActionTool`（排队闸，镜像旧白名单） |
| `Verb` | `ToolExecutor.DescribeAction` 扩展工具人话动词 |
| 执行器（`IToolExecutor.Execute`） | `ToolExecutor.Execute` 分发（替代 switch） |

**反馈链零改动**：执行器返回 `ToolResult.Ok/Fail`；要玩家确认就调 `ShowDramaService`
通用确认窗（`ModIds.DramaExtensionBase` = +220 段）返回 `__pending__` 标记 ——
`DramaGate`/`WsClient` 按 slot/reqId 补发 response 给 Python，整条链与工具名无关。

**两条铁律**（与 Python 侧同）：
1. 内置零行为变化：内置元数据与改造前硬编码表逐字一致（`ToolRegistryCoreTests` 拿
   `BattleFlowCore.Grade` 当 oracle 逐名比对）。**保留两处既存差异**：team 的
   `Battle=Pass`（旧 Grade 不含 team）、`QueueWhenBusy=false`（旧 IsActionTool 不含 team）。
2. 扩展动作工具未声明战斗处置默认 **Queue**（保守，绝不默认放行改世界）。

**新增扩展游戏工具示例**：
```csharp
public class XTeaTool : IToolExecutor {
    public JObject Execute(JObject args) {
        var actor = ToolArgs.BindActor(args, out _, out var fail);
        if (fail != null) return fail;
        // ... 碰 g.world ...
        return ToolResult.Ok(new { served = true });
    }
}
ToolRegistry.Register(new XTeaTool(), new ToolMeta {
    Name = "x_tea", Kind = ToolKind.Action, Verb = "给{0}奉茶",
});
```
Python 侧再注册同名 spec（无 executor → 路由到 C# 桥），双端即接好。

**验证**：`ToolRegistryCoreTests` 45 项 + `BattleFlowCoreTests` 126 项 + 全量 C# 36 工程全绿；
`tests/test_cs_tool_registry_contract.py` 8 条接线点契约；
`scripts/dev/mutate_check_cs_tool_registry.py` 9/9 变异捕获。
端到端模拟：扩展游戏工具穿过 Python 闸门 + 身份注入 + 路由到 C# 桥 + 结果回传渲染；
忙碌时被 Python 闸拦下（不到 C#）。

## 7. 插件发现/加载（接口层三期，feat/tool-registry）

扩展工具**不必改仓库代码**：放一个插件目录到用户数据根，显式启用即自动加载。

```
<用户数据根>/plugins/<id>/
    plugin.json   # {"id","version","api_version":1,"entry":"entry.py","name"?,"description"?}
    entry.py      # def register(host): host.register_tool(ToolSpec(...))
```

- **加载器** `config/plugin_loader.py`：扫描 `config.plugins.enabled` 显式列出的 id →
  校验 manifest（id==目录名 / version / api_version==1 / entry 存在）→ 动态 import entry.py
  → 调 `register(host)`。`PluginHost` 只暴露 `register_tool` 一个口（最小权限）。
- **时序**：注册表 `ensure_loaded` 内置注册后自动加载插件（先于 SystemPrompt 读工具表）。
  装配期一次性 —— 工具表进前缀缓存 hash，**会话中途不增删**，启停插件需重启 Python。
- **四条安全边界**：① 显式启用（enabled 之外不碰，默认空=零回归）；② 失败隔离（单插件
  异常→日志+跳过，内外两层 try-except，绝不拖垮内置）；③ 留痕（LOADED 记 id/version/path/sha256）；
  ④ 版本闸（api_version 不符拒载）。
- **配置**：`config.plugins.enabled`（config_loader 默认 `[]`）。手编 config.json 启用。

示例见 `examples/plugins/x_dice/`（只读掷骰子工具，含启用步骤）。

**验证**：`tests/test_plugin_loader.py` 14 项（显式启用/失败隔离/版本闸/id校验/entry校验/
留痕/幂等/自动加载进工具表/真实回合执行/零回归）；
`scripts/dev/mutate_check_plugin_loader.py` 5/5 变异捕获（含穿透纵深防御的双层变异）。
端到端：插件自动加载→进模型工具表→真实回合执行+渲染。Python 全量 2458 通过。

**边界**：插件只能 import 标准库 + exe 已 bundled 模块 + 自带 vendored 纯 Python 依赖（无 pip）。
Nuitka/PyInstaller 两档外部 .py 动态 import 已用 importlib.util.spec_from_file_location 实现，
**打包形态下的实测留待打包后**（开发机已验证）。C# 插件 DLL 加载是后续期。

## 8. 未做（后续期）

- C# 插件 DLL 加载（Assembly.LoadFrom + IAgentLoopPlugin）—— 后续期。
- 通用确认段 +220 的 **ModExcel 条目需编辑器导出**；不弹确认窗的扩展工具不需要。
- **未真机**：C# 执行/确认窗/结果回传需打包 DLL 部署后实机；插件打包形态 import 待实测。
- UI 开放 / 配置扩展 —— Phase 5/6。