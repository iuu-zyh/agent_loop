"""通讯录分类筛选的接线契约（12-10 功能）

按 DEV_RULES §二："某行注册被删掉也不报错"的地方，都要按字面断言它还在。
本功能最脆的三处：
  ① 三档名单重拉点漏了 RequestCategories → 换存档后筛选条永远空转；
  ② ConfirmPick 的分派漏了 CatAdd → 选人模式点确认干的是**建群**的事（静默错乱）；
  ③ 内置分类名 Python/C# 漂移 → 导入 RPC 报"分类不存在"，玩家看到"点了没反应"。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_presenter_wiring_literals():
    src = _read("csharp/UI/ContactPresenter.cs")
    assert "ContactDuty.RequestCategories();" in src, "开面板不再拉名录 → 筛选条永远空"
    assert re.search(r"CatAdd,\s+//", src), "PickMode.CatAdd 枚举被删"
    assert "if (_pick == PickMode.CatAdd) { ConfirmCategoryAdd(); return; }" in src, \
        "ConfirmPick 漏分派：分类加人的确认键会去建群"
    assert "if (_pick == PickMode.CatAdd) rows = ExcludeCategoryMembers(rows);" in src
    assert "ContactUiBuilder.BuildFilterBar(bg)" in src
    assert "ContactUiBuilder.BuildImportPanel(bg)" in src
    assert "ContactDuty.RemoveCategoryMember(cat, e.Name);" in src, "分类视图 ✕ 的移出接线被删"
    assert "ContactDuty.AddCategoryMembers(cat, items);" in src
    assert "ContactDuty.ToggleCategory(nm, true);" in src
    assert "ContactDuty.ToggleCategory(cat, false);" in src
    assert "ContactDuty.ImportCategory(cat, cands, null," in src
    assert "ContactDuty.ImportCategory(cat, _importCands, confirm," in src, \
        "侧边栏第二次调用必须带同一批候选（Python 只处理 candidates ∩ confirm）"
    assert "if (!inCatView) rows = ExcludeHidden(rows);" in src, \
        "分类视图不套隐藏过滤是 12-10 拍板语义（名录成员是玩家显式放进来的）"


def test_modmain_refresh_points_include_categories():
    src = _read("csharp/app/ModMain.cs")
    n = len(re.findall(r"ContactDuty\.RequestCategories\(\)", src))
    assert n == 3, f"三处重拉点（换档/重连/补发身份）应各有 1 次 RequestCategories，实际 {n}"


def test_contactduty_world_guards():
    src = _read("csharp/contacts/ContactDuty.cs")
    assert '_ws.SendRequest("list_categories"' in src
    assert '_ws.SendRequest("import_category_members"' in src
    assert '_ws.SendRequest("add_category_members"' in src
    assert '_ws.SendRequest("remove_category_member"' in src
    # RequestCategories 必须带未定档闸（与 list_contacts 同一套事故教训）
    m = re.search(r"public static void RequestCategories\(\).*?_ws\.SendRequest\(\"list_categories\".*?ContactStore\.SetCategories",
                  src, re.S)
    assert m, "RequestCategories 结构变了，契约要跟着看一遍"
    body = m.group(0)
    assert "WorldKnown(resp)" in body and "WorldMatches(resp" in body, \
        "名录读侧丢了世界闸 → 换存档会串分类（10-18 事故同款）"


def test_store_mirror_reset_and_ops():
    src = _read("csharp/contacts/ContactStore.cs")
    assert "_categories.Clear();" in src, "ResetForWorld 不清名录 → 上一个存档的分类带进新档"
    for fn in ("SetCategories", "LocalCreateCategory", "LocalDeleteCategory",
               "LocalAddMember", "LocalRemoveMember", "CategoryMembers", "CategoryRemoved"):
        assert re.search(r"public static .*%s\(" % fn, src), f"ContactStore.{fn} 被删"


def test_into_world_baseline_restored_after_reset():
    """12-11 实机定案：进世界 `ResetForWorld` 会清掉判废基准，若不立刻恢复，
    紧随其后的重拉回包整局被静默拒收（症状：导入成功却看不见人）。"""
    src = _read("csharp/app/ModMain.cs")
    m = re.search(r"ContactDuty\.ResetForWorld\(\);.*?ContactDuty\.ExpectWorld\(UnitSnapshot\.PlayerUnitId\(\)\)",
                  src, re.S)
    assert m, "作废与恢复基准的顺序被拆——恢复必须紧跟 ResetForWorld、在重拉之前"


def test_builtin_names_identical_across_languages():
    """Python BUILTIN_CATEGORIES 与 C# ContactCategoryCore.BuiltinNames 逐字同序。"""
    py_src = _read("storage/contacts_store.py")
    m = re.search(r"BUILTIN_CATEGORIES = \((.*?)\)", py_src, re.S)
    assert m
    py_names = re.findall(r'"([^"]+)"', m.group(1))
    cs_src = _read("csharp/contacts/ContactCategoryCore.cs")
    m2 = re.search(r"BuiltinNames =\s*\{(.*?)\}", cs_src, re.S)
    assert m2
    cs_names = re.findall(r'"([^"]+)"', m2.group(1))
    assert py_names == cs_names, f"内置分类名漂移：{py_names} vs {cs_names}"
