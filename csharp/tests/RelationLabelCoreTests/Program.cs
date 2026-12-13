// 通讯录关系标签方向换算（RelationLabelCore.CounterpartCn）单测。
//
// 判错的表现都不报错：玩家是某 NPC 的师父，他那一行却写「师傅」（12-12 用户报障）。
// 认不出来的取值必须原样返回 —— 吞掉或猜一个都会让行副标题变成假信息。
//
// ⚠ 诚实边界：只测换算表；接线由 tests/test_contact_relation_direction_contract.py 锁。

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

        private static void Eq<T>(string name, T got, T want) =>
            Check(name, EqualityComparer<T>.Default.Equals(got, want),
                  "实际=" + (got == null ? "<null>" : got.ToString()) + " 期望=" + (want == null ? "<null>" : want.ToString()));

        private static int Main()
        {
            Console.WriteLine("=== RelationLabelCore 单元测试 ===");

            // —— 有方向的三对，必须两两互逆 ——
            Eq("玩家是 NPC 的师傅 → 行上写徒弟", RelationLabelCore.CounterpartCn("师傅"), "徒弟");
            Eq("玩家是 NPC 的徒弟 → 行上写师傅", RelationLabelCore.CounterpartCn("徒弟"), "师傅");
            Eq("玩家是 NPC 的父母 → 行上写子女", RelationLabelCore.CounterpartCn("父母"), "子女");
            Eq("玩家是 NPC 的子女 → 行上写父母", RelationLabelCore.CounterpartCn("子女"), "父母");
            Eq("玩家是 NPC 的私生子女 → 行上写父母", RelationLabelCore.CounterpartCn("私生子女"), "父母");
            Eq("玩家是 NPC 的义父母 → 行上写义子女", RelationLabelCore.CounterpartCn("义父母"), "义子女");
            Eq("玩家是 NPC 的义子女 → 行上写义父母", RelationLabelCore.CounterpartCn("义子女"), "义父母");

            // 互逆性：再翻一次必须回到原值（漏写一半会在这里红）
            foreach (var cn in new[] { "师傅", "徒弟", "父母", "子女", "义父母", "义子女" })
                Eq("互逆：" + cn, RelationLabelCore.CounterpartCn(RelationLabelCore.CounterpartCn(cn)), cn);

            // —— 对称关系：原样 ——
            foreach (var cn in new[] { "道侣", "情人", "结义", "兄弟姐妹", "陌生" })
                Eq("对称原样：" + cn, RelationLabelCore.CounterpartCn(cn), cn);

            // —— 认不出来 / 空：原样，不吞不猜 ——
            Eq("未知取值原样", RelationLabelCore.CounterpartCn("仇敌"), "仇敌");
            Eq("未来新增枚举原样", RelationLabelCore.CounterpartCn("SomeNewType"), "SomeNewType");
            Eq("空串原样", RelationLabelCore.CounterpartCn(""), "");
            Eq("null → 空串", RelationLabelCore.CounterpartCn(null), "");

            Console.WriteLine();
            if (_fails.Count == 0)
            {
                Console.WriteLine("全部通过：" + _pass + " 项断言");
                return 0;
            }
            Console.WriteLine("失败 " + _fails.Count + " 项 / 通过 " + _pass + " 项");
            return 1;
        }
    }
}
