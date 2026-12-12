/// <summary>
/// 「这个人是不是已故」的**判定顺序**（纯逻辑：零 Unity ⇒ 可编成 net8.0 直接单测）。
///
/// ── 它在防什么 ──────────────────────────────────────────────────────────────
/// 旧实现是「账本里查得到就算死」：`FindDead` 先按 `unit_id` 精准查，**没命中就按名字遍历
/// 整个死亡账本**。而收件人判定拿到的 id 常常是空的（按名开窗、关系层按名解析的人都不进
/// `UnitIdRegistry`），于是**只要世上有一个同名死者，活着的同名 NPC 就被判成已故**
/// —— 本工程早就写明「重名是常态不是例外」（`UnitLookup` 文件头）。表现：人明明活着，
/// 发消息却被回一句「也许是已经遭遇了不测」（12-12 用户报障）。
///
/// ── 判定顺序（四个布尔，短路）──────────────────────────────────────────────
///   ① `aliveById`     精确身份此刻解析得到活体 ⇒ **不是死者**（活人优先，账本一律不看）；
///   ② `ledgerHasId`   精确身份在死亡账本里 ⇒ 是死者（id 是权威身份，不因同名活人改判）；
///   ③ `aliveByName`   走到按名兜底之前，世上还有叫这个名字的活人 ⇒ **不判死**
///                      （同名死者不能顶替活人；代价是"真死者 + 活着的同名者"会被当成活人，
///                        宁可少报一次死亡，不可把活人说死）；
///   ④ `ledgerHasName` 账本里确有这个名字的死者 ⇒ 是死者。
///
/// 四个输入都由接线层（`UnitSnapshot`）现读现给；本核只管"按什么顺序信"。
/// </summary>
namespace AgentLoopBridge
{
    internal static class DeadJudgeCore
    {
        public static bool IsDead(bool aliveById, bool ledgerHasId, bool aliveByName, bool ledgerHasName)
        {
            if (aliveById) return false;
            if (ledgerHasId) return true;
            if (aliveByName) return false;
            return ledgerHasName;
        }
    }
}
