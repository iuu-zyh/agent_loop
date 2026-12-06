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

## 三期：插件发现/加载（同分支续做）

详见 [features/tool-registry.md](../../features/tool-registry.md) §7。要点：
- `config/plugin_loader.py`：用户数据根 plugins/<id>/（plugin.json + entry.py），
  config.plugins.enabled 显式启用；注册表 ensure_loaded 内置后自动加载（先于工具表）。
- 四条安全边界：显式启用 / 失败隔离（内外两层 try-except）/ 留痕（LOADED）/ 版本闸（api_version=1）。
- PluginHost 只暴露 register_tool（最小权限）；装配期一次性加载（前缀缓存铁律）。
- 示例 examples/plugins/x_dice/（只读掷骰子，含启用步骤）。

验证：test_plugin_loader.py 14 项；mutate_check_plugin_loader.py 5/5 捕获。
端到端：插件自动加载→进模型工具表→真实回合执行+渲染。Python 全量 2458 通过/36 跳过/1 失败（exe staleness）。

过程发现：插件安全边界是**纵深防御**（显式启用由 enabled 迭代+早退两层、失败隔离由内外两层
try-except）。单拆一层变异不变红（另一层兜底）——变异脚本改为同时拆两层才触及真正保障点，
这正说明边界稳健。entry 存在性/register 可调用性两处外层检查是冗余防御（由 try-except 兜底）。

未验证：打包形态（Nuitka/PyInstaller）下外部 .py 动态 import 待打包后实测（开发机已验证）；
C# 插件 DLL 加载是后续期；未真机。

## 打包部署验证（2026-12-06 下午）

- **PyInstaller 快速打包**（用户指定开发档）：pack_release.py --build-exe，15.8 MB，泄漏扫描通过。
  （Nuitka 发行档也跑了一次，4.6 分钟，产物在 nuitka/AgentLoopServer.exe。）
- **部署**：deploy_runtime.py 换 exe（md5=d21e6508…）+ DLL（md5=e8b0b6a9…）进游戏目录；
  编辑器两处 DLL 补齐，**三处 md5 一致**。staleness 检查转绿（Nuitka exe mtime 新于源码）。
- **打包形态插件加载实证（Phase 3 核心风险）**：临时启用 x_dice，起打包 exe 服务，
  agent_loop.log 出现 `插件已加载：x_dice v1.0.0（api=1，entry sha256=231d47c7…）`。
  **证明 PyInstaller frozen 形态下 importlib 加载外部 entry.py 正常** —— 即插即用成立。
  验完已恢复用户 config（移除临时启用）、停服务。
- **仍未真机**：游戏内 UI/确认窗反馈链/内置工具实机回归需用户启动游戏验（我无法替代）。
  通用确认段 +220 的 ModExcel 条目仍需编辑器导出（弹确认窗的扩展工具才需要）。