// 通讯录分类判据核（ContactCategoryCore）单测。
//
// 判据偏了的症状都不报错：
//   ① 关系映射漏一支（"义父母"没归进亲人）→ 导入永远拉不到那个人，玩家以为分类坏了；
//   ② 仇人判据与 SubOf 漂移（这里认 friendUnits、那边认负好感）→ 行标"仇敌"却进不了仇人分类；
//   ③ 墓碑判定反了（confirm 的进了 NeedConfirm、没 confirm 的静默复活）→ 玩家删过的人
//      "自己回来了"，正是 12-10 用户点名要侧边栏拦住的行为；
//   ④ 保留名漏一个 → 筛选条出现两枚同字胶囊，点击落到哪枚看渲染顺序。
// 用例形状与 tests/test_categories_store.py 对齐（两边判据必须同一套）。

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

        private static string Join(List<string> xs) => string.Join(",", xs.ToArray());

        private static int Main()
        {
            Console.WriteLine("=== ContactCategoryCore 单元测试 ===");

            // —— 关系映射 ——
            Eq("道侣直通", ContactCategoryCore.RelationCategory("道侣"), "道侣");
            Eq("情人归道侣", ContactCategoryCore.RelationCategory("情人"), "道侣");   // 12-11 反编定案
            Eq("父母归亲人", ContactCategoryCore.RelationCategory("父母"), "亲人");
            Eq("子女归亲人", ContactCategoryCore.RelationCategory("子女"), "亲人");
            Eq("私生子女归亲人", ContactCategoryCore.RelationCategory("私生子女"), "亲人");
            Eq("兄弟姐妹归亲人", ContactCategoryCore.RelationCategory("兄弟姐妹"), "亲人");
            Eq("义父母归亲人", ContactCategoryCore.RelationCategory("义父母"), "亲人");
            Eq("义子女归亲人", ContactCategoryCore.RelationCategory("义子女"), "亲人");
            Eq("结义独立", ContactCategoryCore.RelationCategory("结义"), "结义");
            Eq("师傅直通", ContactCategoryCore.RelationCategory("师傅"), "师傅");
            Eq("徒弟直通", ContactCategoryCore.RelationCategory("徒弟"), "徒弟");
            Eq("陌生无分类", ContactCategoryCore.RelationCategory("陌生"), null);
            Eq("仇敌字面不映射", ContactCategoryCore.RelationCategory("仇敌"), null);
            Eq("未知英文不映射", ContactCategoryCore.RelationCategory("ChildrenPrivate"), null);

            // —— CategoriesOf（0~2 条）——
            Eq("正好感师傅只一条", Join(ContactCategoryCore.CategoriesOf("师傅", 80)), "师傅");
            Eq("负好感无关系=仇人", Join(ContactCategoryCore.CategoriesOf("陌生", -30)), "仇人");
            Eq("徒弟且负好感两条", Join(ContactCategoryCore.CategoriesOf("徒弟", -1)), "徒弟,仇人");
            Eq("零好感不算仇", Join(ContactCategoryCore.CategoriesOf("None", 0)), "");

            // —— 实时补行：姜萌已经显示道侣但从未进 categories.json 的复现形状 ——
            Check("姜萌未导入也属道侣", ContactCategoryCore.ShowLiveMatch("道侣", "道侣", 90, false, false));
            Check("情人按游戏语义归道侣", ContactCategoryCore.ShowLiveMatch("道侣", "情人", 50, false, false));
            Check("不是道侣不能补行", !ContactCategoryCore.ShowLiveMatch("道侣", "师傅", 90, false, false));
            Check("隐藏关系不得自动恢复", !ContactCategoryCore.ShowLiveMatch("道侣", "道侣", 90, true, false));
            Check("移出道侣已有墓碑，不得自动回来", !ContactCategoryCore.ShowLiveMatch("道侣", "道侣", 90, false, true));
            Check("行副标题已显示仇敌时，不以当前道侣补行",
                  !ContactCategoryCore.ShowLiveMatch("道侣", "道侣", -5, false, false)
                    && ContactCategoryCore.ShowLiveMatch("仇人", "道侣", -5, false, false));

            // —— 名字校验 ——
            Eq("空名拒绝", ContactCategoryCore.ValidateName("  ", null) != null, true);
            Eq("超长拒绝", ContactCategoryCore.ValidateName("一二三四五六七八九十十一二", null) != null, true);   // 13 字
            Eq("12字通过", ContactCategoryCore.ValidateName("一二三四五六七八九十十一", null), null);              // 12 字
            Eq("内置撞名拒绝", ContactCategoryCore.ValidateName("道侣", null) != null, true);
            Eq("派生项撞名拒绝", ContactCategoryCore.ValidateName("好友", null) != null, true);
            Eq("全部也拒绝", ContactCategoryCore.ValidateName("全部", null) != null, true);
            var exist = new HashSet<string> { "重点关注" };
            Eq("重名拒绝", ContactCategoryCore.ValidateName("重点关注", exist) != null, true);
            Eq("正常名通过", ContactCategoryCore.ValidateName("仇人名录", exist), null);

            // —— 导入三分（与 Python 用例同形）——
            var members = new HashSet<string>();
            var tomb = new HashSet<string> { "甲" };
            var empty = new HashSet<string>();
            var split = ContactCategoryCore.SplitImport(
                new List<string> { "甲", "乙", "丙" }, members, tomb, empty);
            Eq("静默拉入按候选序", Join(split.Add), "乙,丙");
            Eq("墓碑未批待确认", Join(split.NeedConfirm), "甲");
            Eq("无跳过", split.Skip, 0);

            var split2 = ContactCategoryCore.SplitImport(
                new List<string> { "甲" }, members, tomb, new HashSet<string> { "甲" });
            Eq("批准即拉入", Join(split2.Add), "甲");
            Eq("批准后不再待确认", split2.NeedConfirm.Count, 0);

            var split3 = ContactCategoryCore.SplitImport(
                new List<string> { "乙" }, new HashSet<string> { "乙" }, tomb, empty);
            Eq("已是成员只跳过", split3.Skip, 1);
            Eq("跳过不产生写入", split3.Add.Count == 0 && split3.NeedConfirm.Count == 0, true);

            var page = ContactCategoryCore.GetMenuPage(0, 0, 6);
            Eq("空列表首面", page.Number, 0);
            Eq("空列表末页", page.Last, 0);
            Eq("空列表零行", page.End, 0);
            page = ContactCategoryCore.GetMenuPage(0, 6, 6);
            Eq("满一页无额外分页", page.Last, 0);
            Eq("满一页尾索引", page.End, 6);
            page = ContactCategoryCore.GetMenuPage(1, 7, 6);
            Eq("七个名录有第二页", page.Number, 1);
            Eq("第二页合法起点", page.Start, 6);
            Eq("第二页只有剩余名录", page.End, 7);
            page = ContactCategoryCore.GetMenuPage(999, 13, 6);
            Eq("过大页码夹紧", page.Number, 2);
            Eq("最后名录起索引", page.Start, 12);
            Eq("最后名录尾索引", page.End, 13);
            page = ContactCategoryCore.GetMenuPage(-1, 20, 8);
            Eq("负页码夹紧", page.Number, 0);
            Eq("容量尊重预制件", page.End, 8);
            Eq("保留没有选中时的默认页", ContactCategoryCore.MenuPageContaining(-1, 6), 0);
            Eq("重新打开第七项所在页", ContactCategoryCore.MenuPageContaining(6, 6), 1);
            Eq("超大数不会让尾索引溢出", ContactCategoryCore.GetMenuPage(int.MaxValue, int.MaxValue, 6).End,
                int.MaxValue);

            Console.WriteLine("=== 通过 " + _pass + " / 失败 " + _fails.Count + " ===");
            return _fails.Count == 0 ? 0 : 1;
        }
    }
}
