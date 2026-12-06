/// <summary>
/// ToolRegistry —— 工具注册表接线层（接口层二期，C# 侧）。
///
/// 纯核 `ToolRegistryCore` 存元数据（名字/类型/战斗处置/动词）；本层补两件事：
///   ① `IToolExecutor`：一个工具的真正执行（碰 g.world，返回 ToolResult 信封）；
///   ② 内置 10 工具的注册（元数据 + 薄适配器，逻辑仍在各 *Tool.cs，不搬）。
///
/// 【新增一个碰游戏世界的扩展工具】实现 IToolExecutor + 注册元数据，一次即可：
///   ToolRegistry.Register(new MyTool(), new ToolMeta { Name="x_tea", Kind=Action, ... });
/// 分发（ToolExecutor）、忙碌闸（IsActionTool）、战斗闸（BattleFlowCore.Grade）、
/// 完成开窗（ActionWatcher）全部改读注册表 —— 不必再改任何硬编码清单。
///
/// 【反馈链零改动】执行器返回 ToolResult.Ok/Fail；要玩家确认就调
/// ShowDramaService 的通用确认窗（传 ModIds.DramaExtensionBase 段）返回 __pending__ 标记
/// —— DramaGate/WsClient 按 slot/reqId 补发 response 给 Python，整条链与工具名无关。
///
/// 线程：注册集中在 ModMain.Init（主线程）；执行在主线程工具路径上。
/// </summary>
using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;

namespace AgentLoopBridge
{
    /// <summary>一个工具的执行器。Execute 在主线程调用，返回 ToolResult.Ok/Fail 信封
    /// （或 ShowDramaService.ShowConfirm 的 __pending__ 标记）。</summary>
    internal interface IToolExecutor
    {
        JObject Execute(JObject args);
    }

    /// <summary>薄适配器：把现有静态工具方法包成 IToolExecutor（逻辑不搬，零行为变化）。</summary>
    internal sealed class DelegateExecutor : IToolExecutor
    {
        private readonly Func<JObject, JObject> _fn;
        public DelegateExecutor(Func<JObject, JObject> fn) { _fn = fn; }
        public JObject Execute(JObject args) { return _fn(args); }
    }

    internal static class ToolRegistry
    {
        /// <summary>元数据纯核（忙碌闸/战斗闸/开窗闸读它）。指向纯核进程级默认实例，
        /// BattleFlowCore.Grade 的表外工具查的也是它 —— 同一份元数据，不会两处分家。</summary>
        internal static readonly ToolRegistryCore Core = ToolRegistryCore.Default;

        private static readonly Dictionary<string, IToolExecutor> _executors =
            new Dictionary<string, IToolExecutor>(StringComparer.Ordinal);
        private static bool _builtinLoaded;

        /// <summary>注册一个工具（元数据 + 执行器）。重复名字抛异常。</summary>
        internal static void Register(IToolExecutor executor, ToolMeta meta)
        {
            Core.Register(meta);
            _executors[meta.Name] = executor;
        }

        /// <summary>取执行器（未注册返回 null —— 分发层据此报 unknown tool）。</summary>
        internal static IToolExecutor Executor(string name)
        {
            EnsureBuiltin();
            IToolExecutor e;
            return (name != null && _executors.TryGetValue(name, out e)) ? e : null;
        }

        internal static ToolMeta Meta(string name)
        {
            EnsureBuiltin();
            return Core.Get(name);
        }

        internal static bool IsAction(string name)
        {
            EnsureBuiltin();
            return Core.QueueWhenBusy(name);
        }

        /// <summary>战斗处置（表外工具查注册表元数据；未知工具 Pass，与改造前一致）。</summary>
        internal static ToolVerdict Grade(string name, string op)
        {
            EnsureBuiltin();
            return Core.Grade(name, op);
        }

        /// <summary>内置 10 工具注册（幂等）。元数据由纯核 RegisterBuiltinMeta 派生
        /// （与改造前硬编码表逐字一致）；本层只补执行器映射（逻辑仍在各 *Tool.cs）。</summary>
        internal static void EnsureBuiltin()
        {
            if (_builtinLoaded) return;
            _builtinLoaded = true;

            Core.RegisterBuiltinMeta();

            // 执行器：薄适配器，委派现有静态工具方法（逻辑不搬，零行为变化）。
            _executors["inspect_unit"] = new DelegateExecutor(a => QueryTool.InspectUnit(a));
            _executors["search_units"] = new DelegateExecutor(a => QueryTool.SearchUnits(a));
            _executors["query_world"] = new DelegateExecutor(a => QueryTool.QueryWorld(a));
            _executors["social_relation"] = new DelegateExecutor(a => RelationTool.SocialRelation(a));
            _executors["movement"] = new DelegateExecutor(a => MovementTool.Movement(a));
            _executors["world_ai_action"] = new DelegateExecutor(a => ActionTool.WorldAiAction(a));
            _executors["economy_item"] = new DelegateExecutor(a => EconomyTool.EconomyItem(a));
            _executors["trade"] = new DelegateExecutor(a => EconomyTool.Trade(a));
            _executors["item_acquire"] = new DelegateExecutor(a => AcquireTool.ItemAcquire(a));
            _executors["team"] = new DelegateExecutor(a => TeamTool.Team(a));
        }

        /// <summary>清空（测试用）。</summary>
        internal static void ResetForTest()
        {
            Core.Clear();
            _executors.Clear();
            _builtinLoaded = false;
        }
    }
}