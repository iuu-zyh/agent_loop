/// <summary>
/// ContactCategoryCore —— 通讯录分类的**判据核**（纯逻辑、零 Unity 依赖，可单测）。
///
/// 工程分工（DEV_RULES §二）：这里只放"判定"；写盘在 Python `contacts_store.py`
/// （categories.json 是唯一真相），镜像在 `ContactStore`，RPC 在 `ContactDuty`，
/// 游戏数据采集在 `ContactPresenter`（主线程现取关系层）。
///
/// ★ 与 Python 的镜像关系 ★
/// `categories_store.import_category_members` 做的是同一套三分（静默拉入 / 跳过 /
/// 墓碑待确认）。C# 这份存在的意义是**乐观更新**：点击到回包之间不空等一个 RTT，
/// 本地镜像先按同一判据翻转，回包到达后整体校准。两边判据若漂移，症状是
/// "点完闪一下又变回去"——所以 `tests/test_categories_store.py` 与
/// `csharp/tests/ContactCategoryCoreTests` 用**同一批用例形状**钉住语义。
///
/// 关系中文标签的口径来自 `UnitSnapshot.RelationCn`（Married→道侣、Lover→情人…）；
/// "妻子"在本游戏就是道侣（Married 容器），不单列。仇人判据与 `SubOf` 一致：
/// **负好感即仇**（仇人簿成员 GetRelation 多为 None，只有 intimacy 说话）。
/// </summary>
using System;
using System.Collections.Generic;

namespace AgentLoopBridge
{
    internal static class ContactCategoryCore
    {
        /// <summary>内置分类（顺序 = 筛选条胶囊顺序）。名字**就是键**，
        /// 与 Python `BUILTIN_CATEGORIES` 逐字一致 —— 改一处必须改两处 + 两边的测试。
        /// ★ 没有"情人"（12-11 重扒反编定案）★：游戏自己的关系匹配把 Lover（情人）
        /// 与 Married 一并算"道侣"（`decomp_tool_dump.txt`：`relCn=="道侣"||relCn=="情人"`），
        /// 亲族树上情人关系就标在「道侣」框下 —— 单列"情人"是造一个游戏 UI 不存在的分类。</summary>
        public static readonly string[] BuiltinNames =
        {
            "道侣", "亲人", "结义", "师傅", "徒弟", "仇人",
        };

        /// <summary>筛选条的两个派生项也是保留名（自建分类撞名会让两枚胶囊歧义）。</summary>
        public static readonly string[] ReservedExtra = { "全部", "好友" };

        // Capacity comes from the authored menu's slot count, not from a C# layout constant.
        public readonly struct MenuPage
        {
            public readonly int Number, Last, Start, End;

            public MenuPage(int number, int last, int start, int end)
            {
                Number = number;
                Last = last;
                Start = start;
                End = end;
            }
        }

        public static int MenuPageContaining(int index, int capacity) =>
            Math.Max(0, index) / Math.Max(1, capacity);

        public static MenuPage GetMenuPage(int requested, int count, int capacity)
        {
            count = Math.Max(0, count);
            capacity = Math.Max(1, capacity);
            int last = count > 0 ? (count - 1) / capacity : 0;
            int number = Math.Max(0, Math.Min(requested, last));
            int start = number * capacity;
            return new MenuPage(number, last, start, start + Math.Min(capacity, count - start));
        }

        /// <summary>正式关系（中文标签）→ 内置分类；无对应返回 null。
        /// "情人"归"道侣"（游戏语义，见 `BuiltinNames` 注释）。</summary>
        public static string RelationCategory(string relCn)
        {
            switch (relCn)
            {
                case "道侣": case "情人": return "道侣";
                case "父母": case "子女": case "私生子女":
                case "义父母": case "义子女": case "兄弟姐妹":
                    return "亲人";
                case "结义": return "结义";
                case "师傅": return "师傅";
                case "徒弟": return "徒弟";
                default: return null;      // 陌生/None/仇敌/未知英文 → 不属任何正式分类
            }
        }

        /// <summary>一个人按游戏事实可归入的内置分类（0~2 条：正式关系 + 仇人可并存）。
        /// `intim < 0` 即仇 —— 与 `ContactPresenter.SubOf` 的"仇敌"判据同源。</summary>
        public static List<string> CategoriesOf(string relCn, int intim)
        {
            var outp = new List<string>(2);
            string c = RelationCategory(relCn);
            if (c != null) outp.Add(c);
            if (intim < 0 && c != "仇人") outp.Add("仇人");
            return outp;
        }

        /// <summary>筛选新出现的活人：跟行副标题一样，负好感显示为仇敌，不再显示底下的正式关系。</summary>
        public static bool MatchesDisplayedRelation(string category, string counterpart, int intimacy)
        {
            if (string.IsNullOrEmpty(category)) return false;
            return category == (intimacy < 0 ? "仇人" : RelationCategory(counterpart));
        }

        /// <summary>显式名录成员照旧显示；实时派生只补尚未移出、也未被隐藏的关系。</summary>
        public static bool ShowLiveMatch(string category, string counterpart, int intimacy, bool hidden, bool removed)
        {
            return !hidden && !removed && MatchesDisplayedRelation(category, counterpart, intimacy);
        }

        /// <summary>分类名校验（镜像 Python `_clean_category_name`）。
        /// 返回 null = 通过；否则给玩家看的原句（Python 侧同文案，RPC 报错也兜得住）。</summary>
        public static string ValidateName(string name, ICollection<string> existing)
        {
            string nm = (name ?? "").Trim();
            if (nm.Length == 0) return "分类名不能为空";
            if (nm.Length > 12) return "分类名过长（≤12 字）";
            for (int i = 0; i < BuiltinNames.Length; i++)
                if (nm == BuiltinNames[i]) return "「" + nm + "」是内置分类名，换一个吧";
            for (int i = 0; i < ReservedExtra.Length; i++)
                if (nm == ReservedExtra[i]) return "「" + nm + "」是保留名，换一个吧";
            if (existing != null && existing.Contains(nm)) return "分类「" + nm + "」已存在";
            return null;
        }

        /// <summary>导入三分的结果（形状对齐 Python `import_category_members` 回包）。</summary>
        internal sealed class ImportSplit
        {
            public readonly List<string> Add = new List<string>();
            public readonly List<string> NeedConfirm = new List<string>();
            public int Skip;
        }

        /// <summary>导入候选的本地乐观三分（判据与 Python 逐条一致）：
        ///   · 已是成员 → Skip（不重不漏）；
        ///   · 有墓碑（玩家删过）→ 只有 confirm 点名的才 Add，其余进 NeedConfirm；
        ///   · 从未被操作 → 静默 Add。
        /// `candidates` 是**当前关系**给出的名单（顺序即展示顺序，调用方已排好）。</summary>
        public static ImportSplit SplitImport(IEnumerable<string> candidates,
                                              ICollection<string> members,
                                              ICollection<string> tombstoned,
                                              ICollection<string> confirm)
        {
            var r = new ImportSplit();
            if (candidates == null) return r;
            foreach (var n in candidates)
            {
                if (string.IsNullOrEmpty(n)) continue;
                if (members != null && members.Contains(n)) { r.Skip++; continue; }
                if (tombstoned != null && tombstoned.Contains(n))
                {
                    if (confirm != null && confirm.Contains(n)) r.Add.Add(n);
                    else r.NeedConfirm.Add(n);
                    continue;
                }
                r.Add.Add(n);
            }
            return r;
        }
    }
}
