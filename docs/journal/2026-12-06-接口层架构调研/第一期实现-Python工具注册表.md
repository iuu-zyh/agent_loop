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