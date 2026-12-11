"""mod_intel_store 测试：落盘往返 / 截断预算 / 开关语义 / 摘要预算 / 坏数据兜底"""

from __future__ import annotations

import json
import os
import shutil
import tempfile

import pytest

from agent_loop.storage.mod_intel_store import MAX_MODS, ModIntelService, SUMMARY_MAX


@pytest.fixture()
def root():
    d = tempfile.mkdtemp(prefix="agent_loop_modintel_")
    yield d
    shutil.rmtree(d, ignore_errors=True)


def test_save_list_roundtrip(root):
    svc = ModIntelService(root)
    r = svc.save_mods([
        {"name": "八荒因果", "author": "A", "version": "1.0", "desc": "通缉与寻仇", "kind": "melon"},
        {"name": "MUSI衣柜", "desc": "换装"},
    ])
    assert r["saved"] is True and r["count"] == 2
    mods = svc.list_mods()
    assert [m["name"] for m in mods] == ["八荒因果", "MUSI衣柜"]
    assert mods[1]["kind"] == "melon"          # 缺省补 melon
    # 真落盘
    with open(os.path.join(root, "mod_intel.json"), encoding="utf-8") as f:
        assert json.load(f)["count"] == 2


def test_dedup_and_caps(root):
    svc = ModIntelService(root)
    items = [{"name": f"模组{i}", "desc": "字" * 500} for i in range(60)]
    items.append({"name": "模组0"})            # 重名跳过
    r = svc.save_mods(items)
    assert r["count"] == MAX_MODS
    m = svc.list_mods()[0]
    assert len(m["desc"]) <= 300


def test_enabled_gate(root):
    svc = ModIntelService(root)
    svc.save_mods([{"name": "甲", "desc": "测试模组"}])
    assert svc.summary_text() == ""           # 默认关：数据在盘但不进上下文
    svc.set_enabled(True)
    s = svc.summary_text()
    assert "甲" in s and len(s) <= SUMMARY_MAX
    svc.set_enabled(False)
    assert svc.summary_text() == ""           # 重开关即哑


def test_summary_budget(root):
    svc = ModIntelService(root)
    svc.set_enabled(True)
    svc.save_mods([{"name": f"某某某某某{i}", "desc": "描述描述描述"} for i in range(40)])
    s = svc.summary_text()
    assert len(s) <= SUMMARY_MAX
    assert "……" in s                          # 超预算要有截断痕迹，不许静默丢


def test_detail_and_bad_data(root):
    svc = ModIntelService(root)
    svc.save_mods([{"name": "甲"}, "不是对象", {"no_name": 1}])
    assert svc.detail("甲") is not None
    assert svc.detail("乙") is None
    # 坏文件兜底：写一份垃圾再重读
    with open(os.path.join(root, "mod_intel.json"), "w", encoding="utf-8") as f:
        f.write("{broken")
    svc2 = ModIntelService(root)
    assert svc2.list_mods() == []
    assert svc2.summary_text() == ""


def test_discipline_tail_in_summary(root):
    """世界观闸①：摘要必须带"被动知识"自律指令，且总量仍 ≤300。"""
    from agent_loop.storage.mod_intel_store import DISCIPLINE_TAIL, SUMMARY_MAX
    svc = ModIntelService(root)
    svc.set_enabled(True)
    svc.save_mods([{"name": "甲", "desc": "x" * 300}] +
                  [{"name": f"乙{i}", "desc": "描述"} for i in range(20)])
    s = svc.summary_text()
    assert DISCIPLINE_TAIL in s
    assert len(s) <= SUMMARY_MAX


def test_visibility_levels(root):
    """世界观闸②（三态）：保密级摘要/详情全隐身但面板列表仍可见；
    共识级写成"世间通行常识"；默认级是传闻；重开服务持久。"""
    svc = ModIntelService(root)
    svc.set_enabled(True)
    svc.save_mods([{"name": "甲", "desc": "一"}, {"name": "乙", "desc": "二"}])
    assert "甲" in svc.summary_text() and "模糊传闻" in svc.summary_text()
    r = svc.set_visibility("甲", "hidden")
    assert r["changed"] is True
    assert "甲" not in svc.summary_text() and "乙" in svc.summary_text()
    assert svc.detail("甲") is None
    listed = {m["name"]: m["visibility"] for m in svc.list_mods()}
    assert listed == {"甲": "hidden", "乙": "rumor"}      # 面板看得见全量+等级
    svc.set_visibility("乙", "public")
    s = svc.summary_text()
    assert "世间通行常识：乙" in s
    assert svc.detail("乙")["visibility"] == "public"
    # 非法等级拒收
    import pytest as _p
    with _p.raises(ValueError):
        svc.set_visibility("乙", "topsecret")
    # 重扫后孤儿等级键清掉（甲不在新清单里）
    svc.save_mods([{"name": "乙"}])
    assert svc.detail("乙") is not None
    # 重开服务（重读盘）等级持久
    svc2 = ModIntelService(root)
    assert svc2.detail("乙")["visibility"] == "public"
