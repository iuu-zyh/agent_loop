// 工具注册表纯核（ToolRegistryCore）的单元测试（接口层二期）。
//
// 钉的是**行为**，不是源码字面量：
//   ① 内置 10 工具元数据驱动的战斗处置 == BattleFlowCore.Grade 的内置硬编码表（零行为变化）；
//   ② 忙碌闸白名单（QueueWhenBusy）== 改造前 IsActionTool（含 team=false 的既存差异）；
//   ③ 扩展工具按 kind 自动接线：动作默认 Queue（保守）、只读 Pass、RejectOps 按 op 区分；
//   ④ 重复注册拒绝、未知工具 Pass、动词兜底。
//
// 链接 BattleFlowCore.cs 是为了①：直接拿旧表当 oracle 逐名比对，
// 而不是在测试里再抄一份表（抄一份就是恒真断言，本仓吃过这个亏）。

using System;
using System.Collections.Generic;
using AgentLoopBridge;

namespace AgentLoopBridge.Tests
{
    internal static class Program
    {
        private static int _pass;
        private static readonly List<string> _fails = new List<string>();

        private static void Check(string name, bool ok, string detail = "")
        {
            if (ok) { _pass++; return; }
            _fails.Add(name + (detail.Length > 0 ? "  ｜ " + detail : ""));
            Console.WriteLine("  ✗ " + name + (detail.Length > 0 ? "  ｜ " + detail : ""));
        }

        private static void Eq<T>(string name, T got, T want)
        {
            Check(name, EqualityComparer<T>.Default.Equals(got, want),
                  "实际=" + Show(got) + " 期望=" + Show(want));
        }

        private static string Show<T>(T v)
        {
            if (v == null) return "<null>";
            string s = v.ToString();
            return s.Length == 0 ? "「空」" : s;
        }

        private static ToolRegistryCore Fresh()
        {
            var r = new ToolRegistryCore();
            r.RegisterBuiltinMeta();
            return r;
        }

        private static int Main()
        {
            try
            {
                Group1_BuiltinGradeMatchesOldTable();
                Group2_BuiltinBusyWhitelist();
                Group3_ExtensionActionDefaultsQueue();
                Group4_ExtensionReadonlyPass();
                Group5_ExtensionRejectOps();
                Group6_ExtensionPassOps();
                Group7_DuplicateAndUnknown();
                Group8_Verb();
            }
            catch (Exception e)
            {
                Console.WriteLine("异常: " + e);
                return 2;
            }
            Console.WriteLine();
            if (_fails.Count > 0)
            {
                Console.WriteLine("✗ ToolRegistryCore " + _fails.Count + " 项失败（通过 " + _pass + "）");
                return 1;
            }
            Console.WriteLine("✓ ToolRegistryCore 全部通过（" + _pass + " 项）");
            return 0;
        }

        // ① 内置元数据 Grade == BattleFlowCore.Grade 旧表（逐名逐 op，零行为变化）
        private static void Group1_BuiltinGradeMatchesOldTable()
        {
            var r = Fresh();
            // 覆盖每个内置工具的代表 op（与 BattleFlowCoreTests Group7 同口径）
            var cases = new[]
            {
                new[] { "world_ai_action", "attack" }, new[] { "world_ai_action", "spar" },
                new[] { "world_ai_action", "lun_dao" }, new[] { "world_ai_action", "shuang_xiu" },
                new[] { "world_ai_action", "yao_yue" }, new[] { "world_ai_action", "chuan_gong" },
                new[] { "movement", "teleport" }, new[] { "movement", "summon" }, new[] { "movement", "travel" },
                new[] { "social_relation", "" }, new[] { "social_relation", "chuan_hua" },
                new[] { "social_relation", "jie_yuan" },
                new[] { "economy_item", "" }, new[] { "trade", "" }, new[] { "item_acquire", "" },
                new[] { "team", "" },
                new[] { "inspect_unit", "" }, new[] { "search_units", "" }, new[] { "query_world", "" },
            };
            foreach (var c in cases)
            {
                string name = c[0], op = c[1];
                Eq("内置 Grade " + name + ":" + op, r.Grade(name, op), BattleFlowCore.Grade(name, op));
            }
        }

        // ② 忙碌闸白名单 == 改造前 IsActionTool（6 个，team 不在内）
        private static void Group2_BuiltinBusyWhitelist()
        {
            var r = Fresh();
            string[] busy = { "social_relation", "movement", "world_ai_action", "economy_item", "trade", "item_acquire" };
            foreach (var n in busy)
                Check("忙碌闸含 " + n, r.QueueWhenBusy(n));
            Check("忙碌闸不含 team（既存差异，走自己的邀请闸）", !r.QueueWhenBusy("team"));
            Check("忙碌闸不含只读 inspect_unit", !r.QueueWhenBusy("inspect_unit"));
            Check("忙碌闸不含未知工具", !r.QueueWhenBusy("whatever"));
            // 但 team 仍是动作类（开窗闸用 IsAction，含 team）
            Check("team 是动作类（开窗闸）", r.IsAction("team"));
        }

        // ③ 扩展动作工具未声明战斗处置 → 保守 Queue
        private static void Group3_ExtensionActionDefaultsQueue()
        {
            var r = Fresh();
            r.Register(new ToolMeta { Name = "x_tea", Kind = ToolKind.Action });   // Battle 默认 Pass
            Eq("扩展动作默认战斗处置", r.Grade("x_tea", ""), ToolVerdict.Queue);
            Check("扩展动作进忙碌闸", r.QueueWhenBusy("x_tea"));
            Check("扩展动作是动作类", r.IsAction("x_tea"));
        }

        // ④ 扩展只读工具 → Pass，不进忙碌闸
        private static void Group4_ExtensionReadonlyPass()
        {
            var r = Fresh();
            r.Register(new ToolMeta { Name = "x_dice", Kind = ToolKind.Readonly });
            Eq("扩展只读战斗处置", r.Grade("x_dice", ""), ToolVerdict.Pass);
            Check("扩展只读不进忙碌闸", !r.QueueWhenBusy("x_dice"));
            Check("扩展只读不是动作类", !r.IsAction("x_dice"));
        }

        // ⑤ 扩展动作声明 RejectOps → 点名 op 拒绝，其余排队
        private static void Group5_ExtensionRejectOps()
        {
            var r = Fresh();
            r.Register(new ToolMeta
            {
                Name = "x_duel", Kind = ToolKind.Action,
                Battle = BattlePolicy.RejectOps, RejectOps = new[] { "fight" },
            });
            Eq("扩展 RejectOps 点名 op", r.Grade("x_duel", "fight"), ToolVerdict.Reject);
            Eq("扩展 RejectOps 其余 op", r.Grade("x_duel", "talk"), ToolVerdict.Queue);
        }

        // ⑥ 扩展动作声明 PassOps → 点名 op 放行（不碰世界的动作）
        private static void Group6_ExtensionPassOps()
        {
            var r = Fresh();
            r.Register(new ToolMeta
            {
                Name = "x_note", Kind = ToolKind.Action,
                Battle = BattlePolicy.Queue, PassOps = new[] { "whisper" },
            });
            Eq("扩展 PassOps 点名 op", r.Grade("x_note", "whisper"), ToolVerdict.Pass);
            Eq("扩展 PassOps 其余 op", r.Grade("x_note", "give"), ToolVerdict.Queue);
        }

        // ⑦ 重复注册拒绝；未知工具 Pass（与改造前 fall-through 一致）
        private static void Group7_DuplicateAndUnknown()
        {
            var r = Fresh();
            bool threw = false;
            try { r.Register(new ToolMeta { Name = "inspect_unit", Kind = ToolKind.Readonly }); }
            catch (ArgumentException) { threw = true; }
            Check("重复注册抛异常", threw);
            Eq("未知工具 Grade Pass", r.Grade("no_such", ""), ToolVerdict.Pass);
            Check("未知工具不在忙碌闸", !r.QueueWhenBusy("no_such"));
            Check("未知工具 Get 返回 null", r.Get("no_such") == null);
        }

        // ⑧ 动词：注册模板用模板，否则通用兜底
        private static void Group8_Verb()
        {
            var r = Fresh();
            r.Register(new ToolMeta { Name = "x_tea", Kind = ToolKind.Action, Verb = "给{0}奉茶" });
            Eq("扩展动词模板", r.Verb("x_tea", "", "张三"), "给张三奉茶");
            Check("未知工具动词兜底含对象", r.Verb("no_such", "give", "张三").Contains("张三"));
        }
    }
}