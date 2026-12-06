/// <summary>
/// ToolRegistryCore —— 工具注册表的**纯逻辑核**（接口层二期，C# 侧）。
///
/// 【它解决什么】
/// 新增一个碰游戏世界的工具，过去要在 C# 改好几处硬编码清单：`ToolExecutor` 的 switch、
/// `IsActionTool` 白名单、`BattleFlowCore.Grade` 处置表、`ActionWatcher.ActionTools`、
/// 落点日志表。漏一处就**静默**出错（新动作工具被当只读 → 绕过忙碌/战斗闸；完成后不开窗）。
/// 本核把"一个工具是什么"收敛成一份元数据（名字 + 类型 + 战斗处置 + 动词），注册一次，
/// 各消费方改读它 —— 新增扩展工具只需注册一份元数据 + 一个执行器。
///
/// 【为什么纯逻辑、零 Unity / 零 Newtonsoft】
/// 同 `BattleFlowCore` / `DeferredActionCore`：这里每条规则错在真机上都是静默的，
/// 所以必须能编成 net8.0 控制台程序跑断言（`csharp/tests/ToolRegistryCoreTests`）。
/// 执行器（碰 g.world、用 JObject）不在本核 —— 那是接线层 `ToolRegistry` 的事。
///
/// 【两条铁律】
/// 1. 内置 10 工具的元数据与改造前的硬编码表**逐字一致**（零行为变化）；
/// 2. 扩展动作工具未声明战斗处置时默认 **Queue**（保守：战斗中排队，绝不默认放行改世界）。
/// </summary>
using System;
using System.Collections.Generic;

namespace AgentLoopBridge
{
    /// <summary>一个动作工具此刻该怎么处置。（定义在本核：注册表与战斗闸共享，零依赖。）</summary>
    internal enum ToolVerdict
    {
        /// <summary>照常执行（只读，或不在战前/战中）。</summary>
        Pass = 0,
        /// <summary>排队等此间事了（本身与战斗不冲突，只是此刻弹窗会沉底）。</summary>
        Queue = 1,
        /// <summary>**当场拒绝**：会再开一场仗 / 会把玩家挪走，等会儿补做等于"把已发生的事再办一遍"。</summary>
        Reject = 2,
    }

    /// <summary>工具类型：只读（不改世界，忙碌/战斗时仍允许）/ 动作（改世界或弹窗）。</summary>
    internal enum ToolKind
    {
        Readonly = 0,
        Action = 1,
    }

    /// <summary>战斗处置策略（与 `ToolVerdict` 同义，但本核不依赖 BattleFlowCore，故独立定义）。</summary>
    internal enum BattlePolicy
    {
        /// <summary>照常执行（只读，或本身与战斗不冲突且无需排队）。</summary>
        Pass = 0,
        /// <summary>排队等此间事了。</summary>
        Queue = 1,
        /// <summary>按 op 区分：RejectOps 里的当场拒绝，其余排队。</summary>
        RejectOps = 2,
    }

    /// <summary>一个工具的元数据（纯数据，零依赖）。执行器在接线层另行注册。</summary>
    internal sealed class ToolMeta
    {
        public string Name;
        public ToolKind Kind;
        /// <summary>战斗处置（动作工具有效；只读恒 Pass）。</summary>
        public BattlePolicy Battle = BattlePolicy.Pass;
        /// <summary>Battle=RejectOps 时，这些 op 当场拒绝（如 attack/spar/teleport/summon）。</summary>
        public string[] RejectOps = new string[0];
        /// <summary>Battle=Pass 的例外 op（如 social_relation 的 chuan_hua 不碰世界，不排队）。</summary>
        public string[] PassOps = new string[0];
        /// <summary>动词模板（{0}=对象），排队/完成通知用。空则用通用兜底。</summary>
        public string Verb = "";
        /// <summary>忙碌/发不出去时是否进 DeferredActionQueue（镜像改造前 IsActionTool 白名单）。
        /// 默认 true；内置 team 刻意 false —— 改造前 IsActionTool 不含 team（team 走自己的邀请闸），
        /// 为严格零内置行为变化而保留。注意：这与 Python ACTION_TOOLS（含 team）是**既存差异**，
        /// 非本期引入；是否对齐留待单独决策。</summary>
        public bool QueueWhenBusy = true;
        /// <summary>是否内置（内置元数据由 builtin 表派生，扩展由插件注册）。</summary>
        public bool Builtin;

        public bool IsAction { get { return Kind == ToolKind.Action; } }
    }

    /// <summary>
    /// 工具注册表纯核：名字 → 元数据。消费方（忙碌闸/战斗闸/开窗闸/分发）经它取元数据。
    /// 线程：注册集中在启动期（主线程），查询在主线程工具执行路径上 —— 无并发写。
    /// </summary>
    internal sealed class ToolRegistryCore
    {
        /// <summary>进程级默认实例（纯核）。BattleFlowCore.Grade 的表外工具查它；
        /// 接线层 ToolRegistry 把内置+扩展元数据注册进同一实例。测试可 Clear 后重注。</summary>
        internal static readonly ToolRegistryCore Default = new ToolRegistryCore();

        private readonly Dictionary<string, ToolMeta> _map =
            new Dictionary<string, ToolMeta>(StringComparer.Ordinal);

        /// <summary>注册一份元数据。重复名字抛异常（一个名字只能有一份）。</summary>
        public void Register(ToolMeta meta)
        {
            if (meta == null || string.IsNullOrEmpty(meta.Name))
                throw new ArgumentException("工具元数据缺名字");
            if (_map.ContainsKey(meta.Name))
                throw new ArgumentException("工具重复注册: " + meta.Name);
            // 扩展动作工具未声明战斗处置（Pass）→ 保守 Queue（绝不默认放行改世界）。
            // 内置工具的 Battle 由 builtin 表显式给定，不走这条默认。
            if (!meta.Builtin && meta.Kind == ToolKind.Action && meta.Battle == BattlePolicy.Pass)
                meta.Battle = BattlePolicy.Queue;
            _map[meta.Name] = meta;
        }

        public ToolMeta Get(string name)
        {
            ToolMeta m;
            return (name != null && _map.TryGetValue(name, out m)) ? m : null;
        }

        public bool Contains(string name)
        {
            return name != null && _map.ContainsKey(name);
        }

        public int Count { get { return _map.Count; } }

        public ICollection<string> Names { get { return _map.Keys; } }

        /// <summary>是否动作工具（未知工具返回 false —— 与改造前 IsActionTool 的白名单语义一致）。</summary>
        public bool IsAction(string name)
        {
            var m = Get(name);
            return m != null && m.IsAction;
        }

        /// <summary>忙碌/发不出去时是否进排队闸（镜像改造前 IsActionTool 白名单，含 team=false 的既存差异）。</summary>
        public bool QueueWhenBusy(string name)
        {
            var m = Get(name);
            return m != null && m.IsAction && m.QueueWhenBusy;
        }

        /// <summary>
        /// 战斗处置（纯函数，不读战斗态 —— 态由调用方判，本核只回答"这个工具该怎么处置"）。
        /// 未知工具返回 Pass（与改造前 Grade 的 fall-through 一致；未知工具的执行另由分发层拒）。
        /// </summary>
        public ToolVerdict Grade(string name, string op)
        {
            var m = Get(name);
            if (m == null || !m.IsAction) return ToolVerdict.Pass;
            op = op ?? "";
            if (m.Battle == BattlePolicy.Pass) return ToolVerdict.Pass;
            if (m.Battle == BattlePolicy.Queue)
            {
                // PassOps 例外（如 chuan_hua）：不碰世界，不排队。
                foreach (var p in m.PassOps)
                    if (p == op) return ToolVerdict.Pass;
                return ToolVerdict.Queue;
            }
            // RejectOps：点名的 op 当场拒绝，其余排队。
            foreach (var r in m.RejectOps)
                if (r == op) return ToolVerdict.Reject;
            return ToolVerdict.Queue;
        }

        /// <summary>动词（排队/完成通知用）。未登记动词模板时给通用兜底。</summary>
        public string Verb(string name, string op, string who)
        {
            var m = Get(name);
            if (m != null && !string.IsNullOrEmpty(m.Verb))
                return string.Format(m.Verb, who);
            return "对" + who + "发起动作（" + (op ?? "") + "）";
        }

        /// <summary>清空（测试用）。</summary>
        public void Clear() { _map.Clear(); }

        /// <summary>内置 10 工具的元数据（纯数据，零依赖）。与改造前硬编码表逐字一致：
        /// 战斗处置镜像 BattleFlowCore.Grade 的内置分支；QueueWhenBusy 镜像旧 IsActionTool
        /// 白名单（team=false 的既存差异）。接线层 ToolRegistry 复用本方法再加执行器。
        /// 纯核测试直接调它验证"内置元数据 == 旧表"。</summary>
        public void RegisterBuiltinMeta()
        {
            // 只读三件
            Add("inspect_unit", ToolKind.Readonly, BattlePolicy.Pass, null, null, "", true);
            Add("search_units", ToolKind.Readonly, BattlePolicy.Pass, null, null, "", true);
            Add("query_world", ToolKind.Readonly, BattlePolicy.Pass, null, null, "", true);
            // 动作六件 + team
            Add("social_relation", ToolKind.Action, BattlePolicy.Queue, null, new[] { "chuan_hua" }, "与{0}处理关系", true);
            Add("movement", ToolKind.Action, BattlePolicy.RejectOps, new[] { "teleport", "summon" }, null, "位移", true);
            Add("world_ai_action", ToolKind.Action, BattlePolicy.RejectOps, new[] { "attack", "spar" }, null, "对{0}发起行动", true);
            Add("economy_item", ToolKind.Action, BattlePolicy.Queue, null, null, "向{0}赠送物品", true);
            Add("trade", ToolKind.Action, BattlePolicy.Queue, null, null, "买卖", true);
            Add("item_acquire", ToolKind.Action, BattlePolicy.Queue, null, null, "向{0}取得物品", true);
            // team：动作类（开窗闸含它），但旧 BattleFlowCore.Grade 不含 team → Pass；
            // 旧 IsActionTool 白名单也不含它 → QueueWhenBusy=false。两处既存差异均保留。
            Add("team", ToolKind.Action, BattlePolicy.Pass, null, null, "组队", false);
        }

        private void Add(string name, ToolKind kind, BattlePolicy battle,
            string[] rejectOps, string[] passOps, string verb, bool queueWhenBusy)
        {
            Register(new ToolMeta
            {
                Name = name,
                Kind = kind,
                Battle = battle,
                RejectOps = rejectOps ?? new string[0],
                PassOps = passOps ?? new string[0],
                Verb = verb ?? "",
                QueueWhenBusy = queueWhenBusy,
                Builtin = true,
            });
        }
    }
}