"""12-05 三条用户反馈里两条**静默失效**的护栏（好感负值那条在 test_intim_wiring_contract.py）。

1) 书籍/秘籍整类不可见：
   反编 `DataProps.PropsData::NewMartial`（RVA 0x3CEB3B0）确认秘籍走
   `New(propsID=0, propsType=Martial)`，`propsID` **恒为 0**，而 `ItemProps` 没有 0 号行
   ⇒ `propsItem` 为 null。旧代码 `n = p.propsItem.name` 抛异常后直接 `continue`，
   整类书从背包里消失，且没有任何日志。这里钉住三级取名与分类落点。

2) 索要灵石单次最多 9999：
   唯一上限是 schema 的 maximum（模型按它生成参数）。放宽后不许被改回去。

3) 分类编号按**实际配表**：1丹药 / 2秘籍 / 3装备 / 5材料 / 6·7·8 其它，**没有 4**。
   旧代码 4=材料、5=其他，会把材料塞进"其他"、把货币(0)塞进背包。
"""
from __future__ import annotations

import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CS = ROOT / "csharp"


def _schemas():
    import sys

    parent = str(ROOT.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    return importlib.import_module(f"{ROOT.name}.tools.schemas")


def _props_groups_body() -> str:
    src = (CS / "game" / "UnitSnapshot.cs").read_text(encoding="utf-8")
    return src[src.index("private static JArray PropsGroups("):src.index("private static void FillDesc(")]


def test_martial_books_are_not_silently_skipped():
    """propsItem 为 null 的栈（秘籍）必须继续走 propsInfoBase / martialInfo 取名，不许 continue。"""
    b = _props_groups_body()
    assert "p.propsItem == null ? null : (string)p.propsItem.name" in b, \
        "propsItem 为空时没走容错（旧写法会抛异常后整栈跳过）"
    assert "p.propsInfoBase.name" in b, "没有用 propsInfoBase.name 兜底（游戏自身展示名路径）"
    assert "To<DataProps.MartialData>()" in b and "martialInfo.name" in b, \
        "没有 MartialData.martialInfo.name 兜底"
    assert "if (string.IsNullOrEmpty(n)) continue;" in b, "三级取名都失败时仍应跳过（避免空名入列）"


def test_inventory_categories_match_real_item_type_ids():
    src = (CS / "game" / "UnitSnapshot.cs").read_text(encoding="utf-8")
    assert 'case "材料": return 5;' in src, "材料应映射到实际大类 5（配置里没有 4）"
    assert 'case "其他": return 6;' in src, "其他应映射到归一后的 6"
    assert 'case 5: return "材料";' in src, "type=5 必须显示为材料"
    assert "if (rawType == 0) continue;" in src, "货币(0)不该再进背包分类（已有 money 字段）"
    assert "if (type != 1 && type != 2 && type != 3 && type != 5) type = 6;" in src, \
        "未知/杂项大类必须归其他(6)，不能落回材料"


def test_ask_for_lingshi_is_not_capped_at_9999():
    props = _schemas().ITEM_ACQUIRE["function"]["parameters"]["properties"]
    assert props["count"]["maximum"] >= 99999999, "灵石/道具讨要上限又被压回小值了"
    assert props["items"]["items"]["properties"]["count"]["maximum"] >= 99999999, \
        "items 形态的讨要上限没同步放宽"
