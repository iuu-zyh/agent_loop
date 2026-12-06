# 2026-12-06 接口层架构调研

> 分支：`feat/interface-layer`（基于 master @ dc931de，origin/full-source 同步）。
> 目标：把现有"各司其职"的双端架构改造为**接口层开放**的架构，让第三方可以
> **即插即用地替换/扩展 UI（C# 端）与新增工具（Python 端 + C# 执行端）**。
> 本轮性质：**调研 + 方案设计**，不改业务代码。

## 本文件夹索引

- [调研结论.md](调研结论.md) —— 概要：关键发现、分期、本轮验证
- [现状调研-双端耦合点.md](现状调研-双端耦合点.md) —— 证据基线：双端装配/工具链/UI 链
  全部耦合点（逐条带代码位置）、已有接口雏形盘点、五堵硬墙
- [第一期实现-Python工具注册表.md](第一期实现-Python工具注册表.md) —— Phase 1 落地：
  注册表收编、消费方接线、验证与变异、两个真实缺陷
- 方案正文：[docs/plan-interface-layer.md](../../plan-interface-layer.md)
  （已登记进 docs/README.md §五 计划区）
- 现状文档：[docs/features/tool-registry.md](../../features/tool-registry.md)

## 结论一句话

缺的不是重构，而是**三类注册表（Python 工具契约 / C# 工具执行 / C# 面板与事件路由）
+ 两个加载入口（用户目录 Python entry.py、C# plugin.dll）+ 皮肤 AB 覆盖目录**。
约一半接缝已是接口雏形（@renderer、GameBridge Protocol、PutRuntimePrefab、
ToolPanel 数据驱动等），改造是"把雏形升格为契约"。

## 进度

- [x] 建分支与 journal 目录（2026-12-06）
- [x] Python 端调研：schemas/catalog/unit_refs/text_render/bridge/ws_channel/
      system_prompt/room_flow/server 装配（10 处耦合点定位）
- [x] C# 端调研：ToolExecutor/WsClient/ModMain/ModAbRes/ChatLauncher/UiComposer/
      AbChatPanel/ToolPanel/BattleFlowGate/ModIds（6 处耦合点 + UI 9 处定位）
- [x] 耦合点梳理与接口层方案（docs/plan-interface-layer.md，六期分期）
- [x] 收尾：链接校验、CHANGELOG、提交（见 CHANGELOG 2026-12-06 条）

> 详文暂留本目录（任务进行中，后续每期落地时续写）；整体完工后详文移入
> `docs/archive/journal/`，本目录只留 README（DEV_RULES §十二.10）。