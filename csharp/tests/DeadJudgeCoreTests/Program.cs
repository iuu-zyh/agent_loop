// 死者判定顺序（DeadJudgeCore.IsDead）单测。
//
// 四个输入：aliveById / ledgerHasId / aliveByName / ledgerHasName。
// 关键在两条"活人优先"：
//   · 精确身份活着 ⇒ 一律不是死者（哪怕账本里有同名死者）；
//   · 按名兜底前先看有没有同名活人 ⇒ 有就不判死（12-12 报障的那条）。
//
// ⚠ 诚实边界：只测判定顺序；四个布尔怎么读由 UnitSnapshot 负责，接线由
//   tests/test_dead_judge_contract.py 锁。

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

            // ① 精确身份活着：账本里就算有同名死者也不判死
            Eq("id 活着（账本无）→ 活", DeadJudgeCore.IsDead(true, false, false, false), false);
            Eq("id 活着（账本同名有）→ 活", DeadJudgeCore.IsDead(true, true, true, true), false);

            // ② 精确身份在账本里：id 是权威身份，不因同名活人改判
            Eq("id 在账本（无同名活人）→ 死", DeadJudgeCore.IsDead(false, true, false, false), true);
            Eq("id 在账本（另有同名活人）→ 死", DeadJudgeCore.IsDead(false, true, true, true), true);

            // ③ 按名兜底前：有同名活人就不判死（报障的那条）
            Eq("无 id + 同名活人 + 账本同名死者 → 活", DeadJudgeCore.IsDead(false, false, true, true), false);
            Eq("无 id + 同名活人 + 账本无 → 活", DeadJudgeCore.IsDead(false, false, true, false), false);

            // ④ 兜底：既无 id 命中也无同名活人，才认账本里的名字
            Eq("无 id + 无同名活人 + 账本同名 → 死", DeadJudgeCore.IsDead(false, false, false, true), true);
            Eq("四否 → 活", DeadJudgeCore.IsDead(false, false, false, false), false);

            // 穷举 16 种组合：只允许"id 活着 → 活"「id 在账本 → 死」两条短路，
            // 其余落到"同名活人 → 活 / 否则账本同名"。
            for (int mask = 0; mask < 16; mask++)
            {
                bool a = (mask & 1) != 0, b = (mask & 2) != 0, c = (mask & 4) != 0, d = (mask & 8) != 0;
                bool want = a ? false : b ? true : c ? false : d;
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
