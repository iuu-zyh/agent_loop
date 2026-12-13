// 死者判定顺序（DeadJudgeCore.IsDead）单测。
//
// 四个输入：aliveById / aliveByName / ledgerHasId / ledgerHasName。
// 核心只有一句话：**世上还找得到这个人（按 id 或按名）就绝不判死**，账本一律不看；
// 只有"世界里确实没有他"时，账本命中才作数。
//
// ⚠ 诚实边界：只测判定顺序；四个布尔怎么读由 UnitSnapshot 负责，接线由
//   tests/test_contact_relation_direction_contract.py 锁。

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

        private static void Eq(string name, bool got, bool want) =>
            Check(name, got == want, "实际=" + got + " 期望=" + want);

        private static int Main()
        {
            Console.WriteLine("=== DeadJudgeCore 单元测试 ===");

            // ① 活人优先：按 id 或按名找得到 ⇒ 账本命中也不算死
            Eq("id 活着（账本无）→ 活", DeadJudgeCore.IsDead(true, false, false, false), false);
            Eq("id 活着（账本 id 命中）→ 活", DeadJudgeCore.IsDead(true, false, true, false), false);
            Eq("id 活着（账本同名命中）→ 活", DeadJudgeCore.IsDead(true, false, false, true), false);
            Eq("按名有活人（账本 id 命中）→ 活", DeadJudgeCore.IsDead(false, true, true, false), false);
            Eq("按名有活人（账本同名命中）→ 活", DeadJudgeCore.IsDead(false, true, false, true), false);
            Eq("按名有活人（账本全命中）→ 活", DeadJudgeCore.IsDead(false, true, true, true), false);

            // ② 世界里确实没有他：账本按 id 命中 ⇒ 死
            Eq("无活体 + 账本 id 命中 → 死", DeadJudgeCore.IsDead(false, false, true, false), true);
            Eq("无活体 + 账本 id 与名都命中 → 死", DeadJudgeCore.IsDead(false, false, true, true), true);

            // ③ 无活体 + 账本只有名字 ⇒ 死；账本什么都没有 ⇒ 活
            Eq("无活体 + 账本同名命中 → 死", DeadJudgeCore.IsDead(false, false, false, true), true);
            Eq("四否 → 活", DeadJudgeCore.IsDead(false, false, false, false), false);

            // 穷举 16 种组合：唯一允许判死的形态是"两个活体判据都为假"且账本至少命中一条
            for (int mask = 0; mask < 16; mask++)
            {
                bool a = (mask & 1) != 0, b = (mask & 2) != 0, c = (mask & 4) != 0, d = (mask & 8) != 0;
                bool want = (a || b) ? false : (c || d);
                Eq("穷举 " + mask.ToString("X"), DeadJudgeCore.IsDead(a, b, c, d), want);
            }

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
