/// <summary>
/// 「这个人是不是已故」的**判定顺序**（纯逻辑：零 Unity ⇒ 可编成 net8.0 直接单测）。
///
/// ── 它在防什么 ──────────────────────────────────────────────────────────────
/// 旧实现是「账本里查得到就算死」：`FindDead` 先按 `unit_id` 精准查，没命中就**按名遍历
/// 整个死亡账本**。两个问题叠在一起：
///   · 收件人判定拿到的 id 常常是空的（按名开窗、关系层按名解析的人都不进 `UnitIdRegistry`），
///     于是**只要账本里有一个同名死者，活着的同名 NPC 就被判成已故**；
///   · **账本命中 ≠ 此刻人不在世上**：账本属于存档数据（引擎在 `WorldUnitBase.Die()` 里
///     `AddUnitDie` 写入），它与当前世界容器可能不同步，登记表给的 id 也可能是陈旧的。
///     表现：人明明活着，发消息却被回一句「也许是已经遭遇了不测」（12-12 用户报障）。
///
/// ── 判定顺序（四个布尔，短路）──────────────────────────────────────────────
///   ① `aliveById` / `aliveByName`：**世上还找得到这个人（按 id 或按名）⇒ 一律不是死者**，
///      账本一个字节都不看。代价是"真死者 + 活着的同名者"会被当成活人 ——
///      宁可少报一次死亡，不可把活人说死。
///   ② `ledgerHasId`   精确身份在死亡账本里 ⇒ 是死者；
///   ③ `ledgerHasName` 账本里确有这个名字的死者 ⇒ 是死者。
///
/// 四个输入都由接线层（`UnitSnapshot`）现读现给；本核只管"按什么顺序信"。
/// </summary>
namespace AgentLoopBridge
{
    internal static class DeadJudgeCore
    {
        public static bool IsDead(bool aliveById, bool aliveByName, bool ledgerHasId, bool ledgerHasName)
        {
            if (aliveById || aliveByName) return false;
            if (ledgerHasId) return true;
            return ledgerHasName;
        }
    }
}
