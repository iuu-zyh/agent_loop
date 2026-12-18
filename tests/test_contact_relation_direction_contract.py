"""通讯录关系人称方向 / 死者判定顺序 / L1 关系短语方向（12-12 用户报障）。

三件事都属「静默出错」：不抛异常、不缺字段，只是**说反了**或**说错了人**。

## ① 通讯录行副标题的人称（玩家是某 NPC 的师父，那一行却写「师傅」）

引擎的关系簿是「**我的**簿子」：`relationData.GetRelation(对方)` 回答的是「**对方是我的什么**」。
`ContactPresenter.SubOf` 读的是**这位 NPC 的**簿子 ⇒ 拿到的是「玩家是他的什么」，
原样贴到他那一行上，人称就是反的。`known.json`（已故行唯一的关系来源）存的也是这个口径。

修法：**渲染侧统一翻面**（`RelationLabelCore.CounterpartCn`），存储侧一个字不动 ——
改存储的话，老快照里已经死掉的人再也推不出新快照，会永远是反的。

## ② 死亡判定（NPC 没死，对话却提示「也许是已经遭遇了不测」）

旧 `IsDead` = `FindDead`：`unit_id` 没命中账本就**按名遍历整个死亡账本**。
而收件人判定拿到的 id 常常是空的（按名开窗 / 关系层按名解析的人都不进 `UnitIdRegistry`），
于是**只要世上有一个同名死者，活着的同名 NPC 就被判成已故**（本工程：重名是常态）。

用户复报「实际上不存在同名」⇒ 剩下的可能是：**账本里确有他的记录，但他此刻还活着**
（账本属于存档数据、与世界容器可能不同步；登记表给的 id 也可能是陈旧的）。

修法：判定顺序改成**活人优先**——按 id **或按名**只要还找得到活人，账本一个字节都不看；
世界里确实没有他，账本命中才作数。顺序收在纯核 `DeadJudgeCore`，判死留一行证据日志。

## ③ L1 玩家段的师徒方向（「你与他结着师傅之谊」读不出谁是师傅）

`raw.relations.player.relation` 与同席段同源，都是「对方是我的什么」。
有方向的关系必须写成「{ta}是你的X」，模型猜反了整段自称（徒儿/师尊）都跟着错。

## 本文件钉的是**接线**（判据本身在 `csharp/tests/*CoreTests` 与本文件的 Python 行为用例里）
"""
from __future__ import annotations

import re
from pathlib import Path

from agent_loop.agent.system_prompt import SystemPrompt

ROOT = Path(__file__).resolve().parents[1]
CS = ROOT / "csharp"


def _read(rel: str) -> str:
    return (CS / rel).read_text(encoding="utf-8")


def _strip_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _body(src: str, signature: str) -> str:
    """按花括号配平抽出一个方法体（签名必须唯一命中）。"""
    assert src.count(signature) == 1, f"签名不唯一（{src.count(signature)} 次）：{signature}"
    i = src.index(signature)
    j = src.index("{", i)
    depth = 0
    for k in range(j, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                return src[j:k + 1]
    raise AssertionError(f"方法体没闭合：{signature}")


# ---------------------------------------------------------------------------
# ① 通讯录行：人称方向
# ---------------------------------------------------------------------------

def test_live_row_flips_the_directed_relation():
    """活人行的关系标签必须过 `CounterpartCn` —— 少了它就是用户报的那句「我是他师父却写师傅」。"""
    source = _read("UI/ContactPresenter.cs")
    assert "TryCurrentRowRelation" in _strip_comments(_body(source, "private static string SubOf(ContactEntry e)"))
    body = _strip_comments(_body(source, "private static bool TryCurrentRowRelation("))
    assert re.search(r"RelationLabelCore\.CounterpartCn\(\s*UnitSnapshot\.RelationCn\(relEn\)\s*\)", body), (
        "活人行没有把 NPC 簿口径翻成玩家视角 —— 玩家是某 NPC 的师父时，他那一行会写「师傅」"
    )
    # 读数口径不许被顺手改掉：仍然读 NPC 自己的簿子（改成玩家簿子会让「一侧没写全」的关系整条消失）
    assert "ud.relationData.GetRelation(player)" in body


def test_dead_row_flips_the_snapshot_relation_too():
    """已故行的关系来自 `known.json`（NPC 簿口径），同样必须翻面 —— 否则活人行对了、死者行还反着。"""
    body = _strip_comments(_body(_read("UI/ContactPresenter.cs"), "private static string SubOf(ContactEntry e)"))
    assert re.search(r"RelationLabelCore\.CounterpartCn\(\s*ContactStore\.KnownRelation\(e\.Name\)\s*\)", body), (
        "已故行没有翻面 —— 快照里的关系标签是 NPC 簿口径（「玩家是他的什么」）"
    )


def test_snapshot_write_side_stays_npc_book_perspective():
    """★ 反向钉 ★ 存储侧**不许**翻面。

    翻面只在渲染侧做（见文件头）：老快照里已经死掉的人再也推不出新快照，
    写侧一改，老数据的已故行会被**翻两次**变回反的。
    """
    body = _strip_comments(_body(_read("game/RelationNetwork.cs"), "public static List<KnownContact> ToContactSnapshot(List<WorldUnitBase> units)"))
    assert "CounterpartCn" not in body, "快照写侧做了翻面 —— 老快照的已故行会被翻两次"
    assert "relationData.GetRelation(player)" in body, "快照的关系读数口径被改了"


# ---------------------------------------------------------------------------
# ② 死亡判定：活人优先
# ---------------------------------------------------------------------------

def test_is_dead_checks_alive_before_the_ledger():
    """`IsDead` 必须先问「精确身份此刻是不是活体」，再问账本。"""
    body = _strip_comments(_body(_read("game/UnitSnapshot.cs"), "public static bool IsDead("))
    assert "AliveById(unitId)" in body, "没先查活体 —— 活着的 NPC 仍可能被同名死者顶替"
    assert "DeadJudgeCore.IsDead(" in body, "判定顺序没有收进纯核（判据归核，见 DEV_RULES §一②）"


def test_id_lookup_never_falls_back_to_name_inside_is_dead():
    """★ 报障的那一刀 ★ 按 id 查账本时**不许**顺手按名兜底。

    `FindDead(unitId, name)` 在 id 没命中时会遍历账本按名找 —— 正是「同名死者顶替活人」的入口。
    `IsDead` 里查 id 那一次必须把 `name` 传空。
    """
    body = _strip_comments(_body(_read("game/UnitSnapshot.cs"), "public static bool IsDead("))
    assert re.search(r"FindDead\(\s*unitId\s*,\s*null\s*,", body), (
        "查 id 时没有关掉按名兜底 —— 同名死者在世时活人照样被判死"
    )
    assert not re.search(r"FindDead\(\s*unitId\s*,\s*name\s*,", body), (
        "IsDead 里出现了带 name 的 id 查询（会按名兜底）"
    )


def test_any_living_unit_Blocks_the_ledger_entirely():
    """★ 12-12 用户复报（"不存在同名"）★ **按 id 或按名只要还找得到活人，账本一律不看**。

    账本命中只说明"引擎给这个人记过一笔死亡"，不等于"他此刻不在世上"（账本属于存档数据、
    与世界容器可能不同步；登记表给的 id 也可能是陈旧的）。所以两道活体判据必须排在
    **两条账本查询之前**，而不是只挡按名那一条。
    """
    body = _strip_comments(_body(_read("game/UnitSnapshot.cs"), "public static bool IsDead("))
    i_alive_id = body.index("AliveById(unitId)")
    i_alive_name = body.index("AliveByName(name)")
    i_ledger_id = body.index("FindDead(unitId, null,")
    i_ledger_name = body.index("FindDead(null, name,")
    assert i_alive_id < i_ledger_id and i_alive_id < i_ledger_name, "按 id 查活体排在账本之后（等于没闸）"
    assert i_alive_name < i_ledger_id and i_alive_name < i_ledger_name, (
        "按名查活体排在账本之后 —— 账本里有记录但人还活着时，活人照样被判死"
    )


def test_positive_verdict_leaves_evidence():
    """判死必须留一行证据（哪条路命中、账本 id / 账本名）—— 否则下次再出现只能靠猜。"""
    body = _strip_comments(_body(_read("game/UnitSnapshot.cs"), "public static bool IsDead("))
    assert "判定已故" in body and "ModMain.P(" in body, "判死没有留证据日志"
    assert "DeadName(dieData)" in body, "证据里没有账本里的名字（无法核对「是不是同一个人」）"


def test_alive_by_id_verifies_the_returned_unit_id():
    """`GetUnit` 对查不到的串会**按名兜底** ⇒ 判「活着」必须回验 unitID 相等。"""
    body = _strip_comments(_body(_read("game/UnitSnapshot.cs"), "private static bool AliveById(string unitId)"))
    assert "got == unitId" in body, "没有回验 unitID —— 按名兜底回来的同名者会被当成精确命中"


def test_temp_page_death_check_passes_the_registry_id():
    """「临时」页的死者剔除要带上登记表里的精确 id（有 id 才走 O(1)，也不必全图按名扫）。"""
    body = _strip_comments(_body(_read("UI/ContactPresenter.cs"), "private void MergeHeardIntoContacts()"))
    assert "UnitSnapshot.IsDead(heardId, name)" in body, (
        "「临时」页仍按空 id 查死者 —— 每个名字都要全图扫一遍"
    )


# ---------------------------------------------------------------------------
# ③ 进世界：作废镜像必须排在宣告身份之前（临时页「加载中」/ 死者消失的根因）
# ---------------------------------------------------------------------------

def test_world_entry_resets_contacts_before_declaring_identity():
    """★ 12-12 真机根因 ★ `ContactDuty.ResetForWorld()` 会清掉回包判废基准 `_expectedWorld`，
    而 `WorldMatches` 对空基准 fail-closed。作废若排在 `FillWorldIdentity` 之后，
    本次进世界发起的四条重拉**整局被判废**：临时页永远「加载中」、手动好友与已故层整局不出现。
    """
    body = _strip_comments(_body(_read("app/ModMain.cs"), "private void OnIntoWorldEvent(ETypeData e)"))
    i_reset = body.index("ContactDuty.ResetForWorld()")
    i_fill = body.index("FillWorldIdentity(")
    i_pull = body.index("RequestManualContacts()")
    assert i_reset < i_fill, (
        "作废排在宣告身份之后 —— 刚宣告的存档身份被抹掉，本次进世界的四条重拉整局被判废"
    )
    assert i_fill < i_pull, "重拉必须排在宣告身份之后（否则拿回的是上一个存档的答案）"


# ---------------------------------------------------------------------------
# ④ L1 关系短语：有方向的必须点名
# ---------------------------------------------------------------------------

def test_directed_relations_name_who_is_which():
    for rel in ("师傅", "徒弟", "父母", "子女", "私生子女", "义父母", "义子女"):
        assert SystemPrompt._relation_phrase(rel, "他") == f"他是你的{rel}", rel
        assert SystemPrompt._relation_phrase(rel, "她") == f"她是你的{rel}", rel


def test_symmetric_and_special_relations_keep_their_wording():
    """对称关系与「不是关系的关系」措辞不变 —— 改它们会打掉既有回归断言。"""
    assert SystemPrompt._relation_phrase("道侣", "她") == "你与她结着道侣之谊"
    assert SystemPrompt._relation_phrase("好友", "他") == "你与他结着好友之谊"
    assert SystemPrompt._relation_phrase("仇敌", "他") == "你与他已是仇敌"
    assert SystemPrompt._relation_phrase("陌生", "他") == "你与他素不相识"
    assert SystemPrompt._relation_phrase("", "他") == ""
    assert SystemPrompt._relation_phrase(None, "他") == ""
