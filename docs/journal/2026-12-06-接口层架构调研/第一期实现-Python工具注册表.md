# 第一期实现：Python 工具注册表（feat/tool-registry）

> 2026-12-06。方案 Phase 1 落地：把"新增工具改十几处"收编为"注册一份 spec 自动接线"。
> 现状文档：[docs/features/tool-registry.md](../../features/tool-registry.md)。

## 改了什么（按模块）

- **新增** `tools/registry.py`（纯核：ToolSpec + ToolRegistry，零项目依赖）、
  `tools/builtin_tools.py`（聚合内置 10 工具 + 收编 movement/chuan_hua 两个特判为钩子）。
- **接线消费方**（内置返回值逐字不变）：system_prompt（工具表/排序）、dialogue_agent
  （忙碌闸/身份注入/保留键/落定钩子）、schemas（get_tool_by_name/shape_error/register_extension）、
  unit_refs（inject_ids/strip_reserved_args 接受可选表，模块仍零依赖）、text_render（扩展渲染器）、
  catalog（扩展目录/对账）、room_flow（群聊闸末尾按 room_policy）、bridge（RoutingGameBridge）、
  server（装配路由桥）。
- **测试**：新增 `tests/test_tool_registry.py`（接线点行为契约）；替换
  `test_tool_group_consistency.py` 里锁源码字面量的忙碌闸断言为注册表行为断言；
  新增 `scripts/dev/mutate_check_tool_registry.py`（12 条变异）。

## 验证到哪

- 注册表派生视图与既有单一来源**逐字一致**（schema/渲染器是同一对象，非复制）。
- 扩展工具穿越真实 DialogueAgent 回合：只读忙碌放行、动作忙碌拦、群聊默认 block、
  身份注入到达执行器、保留键抹除（用扩展独有键 recipient_id 钉住）、本地 executor 执行、渲染进账本。
- 内置 inspect_unit 全链路零变化。
- 定向测试 414 通过；**全量 2436 通过 / 36 跳过 / 1 失败**。
- 变异验证 **12/12 捕获**（每个接线点回退后对应测试变红）。

## 没验证的 / 唯一失败

- 全量唯一失败 `test_dead_inspect_contract.py::test_packaged_exe_is_not_stale`：
  这是**部署 staleness 检查**（断言打包 exe 的 mtime 不落后于源码）。本期改了 Python 源码
  但**未重新打包 Nuitka exe**（打包是独立部署步骤，需专门 venv，5~15 分钟）。与代码正确性无关。
  重新打包后即绿。**未真机验证**（本期纯 Python 逻辑，按 DEV_RULES 验证强度匹配改动性质，
  单测+变异已覆盖；真机验收留待打包部署后）。
- C# 侧未动：扩展**游戏**工具的战斗闸处置、C# 执行注册表是 Phase 2/4，本期不做。

## 过程中的两个真实缺陷（变异验证抓出）

1. `room_policy` 默认值设计：最初默认 `ROOM_DIRECT` + `__post_init__` 强制动作类 block，
   无法区分"显式 direct"与"默认 direct"，把显式 direct 也误强制成 block。
   改为默认 `None`（未声明），按 kind 取默认，显式值保留。
2. 两条变异漏网 → 测试只查了注册表视图、没查消费方真的接线：
   ④保留键测试改用扩展独有键 recipient_id（内置表没有它，回退内置表会漏抹）；
   ⑨工具表测试改查 system_prompt.assemble 真的装了扩展工具。
   这正是"测试要钉接线点行为、不是锁字面量"的体现。

## 二期：C# 工具注册表（同分支续做）

详见 [features/tool-registry.md](../../features/tool-registry.md) §6。要点：
- `ToolRegistryCore.cs`（纯核，零 Unity/Newtonsoft）+ `ToolRegistry.cs`（接线层 IToolExecutor）。
  ToolExecutor 分发 / IsActionTool / BattleFlowCore.Grade 表外 / ActionWatcher / DescribeAction
  全部改读注册表；ToolVerdict 枚举移进纯核（共享）。
- 内置零行为变化：ToolRegistryCoreTests 拿 BattleFlowCore.Grade 当 oracle 逐名比对。
  **保留 team 两处既存差异**（Battle=Pass、QueueWhenBusy=false）——变异测试抓出我最初
  把 team 标 Queue 会改变旧行为，已修正。
- 扩展动作工具战斗处置默认 Queue（保守）；通用确认段 ModIds +220（ModExcel 需编辑器导出）。
- 反馈链（DramaGate/WsClient 挂起补发）与工具名无关，零改动复用。

验证：ToolRegistryCoreTests 45 + BattleFlowCoreTests 126 + 全量 C# 36 工程全绿；
test_cs_tool_registry_contract.py 8 条接线契约；mutate_check_cs_tool_registry.py 9/9 捕获。
端到端模拟扩展游戏工具 x_tea：Python 闸门放行 + 身份注入 target_id 到达 C# 帧 + 路由到桥
+ 结果回传渲染；忙碌时被 Python 闸拦下（不到 C#）。
Python 全量 2444 通过 / 36 跳过 / 1 失败（exe staleness，与代码无关）。

过程修复：ToolVerdict 移动后 BattleFlowSim/TeamJoinCoreTests 需补链接纯核；
6 个锁旧 C# 字面量的 Python 契约测试（switch case / ActionTools HashSet / Grade 结尾 /
自检类清单 / 立绘扫描误读注释）按"钉接线点"指引替换；注释里的 ShowConfirm(通用段,…)
措辞会被立绘扫描器误当调用点，已改写。

未验证：未真机（C# 执行/确认窗/回传需打包 DLL 部署后实机）；exe 未重新打包；
通用确认段 ModExcel 条目需编辑器导出。