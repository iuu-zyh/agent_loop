/// <summary>
/// 关系标签的**方向换算**（纯逻辑：零 Unity ⇒ 可编成 net8.0 直接单测）。
///
/// ── 为什么需要它 ────────────────────────────────────────────────────────────
/// 引擎的关系簿是「**我的**簿子」，`relationData.GetRelation(对方)` 返回的枚举回答的是
/// 「**对方是我的什么**」（`RelationTool` 的 `bai_shi` / `shou_tu` 注释与神识传音反编
/// `playerUnit…IsRelation(unit, 9)` 都是这个口径）：
///   · NPC 的簿子里 `Master` = **玩家**是这位 NPC 的师傅；
///   · 玩家的簿子里 `Master` = 这位 NPC 是**玩家**的师傅。
///
/// 通讯录的行是「这个人」，副标题要回答的是「**他是我的什么**」——把 NPC 簿子里的
/// 枚举原样贴上去，人称就是反的（12-12 用户报障：我是他师父，他那一行却写「师傅」）。
///
/// ── 为什么在**渲染侧**换算，而不是改存储 ────────────────────────────────────
/// `known.json`（关系层快照）里存的就是 NPC 簿口径的中文标签，已故行只能读它。
/// 在渲染侧统一换算，活人行与已故行口径一致，老快照里的已故行也一并改对；
/// 改存储侧则老快照的已故行永远是反的（人死后就没法再推一次快照）。
///
/// ── 只换算**有方向**的关系 ─────────────────────────────────────────────────
/// 道侣 / 情人 / 夫妻 / 结义 / 兄弟姐妹是双向对称的，换算等于原样返回；
/// 父母↔子女、义父母↔义子女、师傅↔徒弟 才需要翻面。
/// 认不出来的取值（仇敌 / 陌生 / 未来新增的枚举）**原样返回** —— 不猜、不吞。
/// </summary>
using System.Collections.Generic;

namespace AgentLoopBridge
{
    internal static class RelationLabelCore
    {
        /// <summary>NPC 簿口径（「对方是我的什么」）→ 通讯录行口径（「这个 NPC 是我的什么」）。</summary>
        private static readonly Dictionary<string, string> _flip = new Dictionary<string, string>
        {
            { "师傅", "徒弟" },
            { "徒弟", "师傅" },
            { "父母", "子女" },
            { "子女", "父母" },
            // 私生子女：玩家是 NPC 的私生子女 ⇒ 这位 NPC 是玩家的父母（生父/生母一方）。
            { "私生子女", "父母" },
            { "义父母", "义子女" },
            { "义子女", "义父母" },
        };

        /// <summary>
        /// 把「对方是我的 X」翻成「我是对方的 X」。
        /// 空串 / 认不出来的取值原样返回（调用方自己判空）。
        /// </summary>
        public static string CounterpartCn(string cn)
        {
            if (string.IsNullOrEmpty(cn)) return cn ?? "";
            string flipped;
            return _flip.TryGetValue(cn, out flipped) ? flipped : cn;
        }
    }
}
