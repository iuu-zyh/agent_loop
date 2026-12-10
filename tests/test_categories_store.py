"""categories.json（通讯录分类名录）测试：合成读 / CRUD / 墓碑 / 导入三分 / 未定档闸

判据来源（docs/journal/2026-12-10-通讯录分类筛选/README.md）：
- 内置分类读时合成（盘上没有也要有七条空目）；
- 墓碑（removed）钉住"玩家删过谁"：导入**绝不静默拉回**，只能经 confirm 批准；
- 任何路径重新加入 = 销墓碑；
- 未定档（require_world + 无 world_id）→ 读空表 + 写报错，与 contacts.json 同一套闸。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile

import pytest

from agent_loop.storage.contacts_store import (BUILTIN_CATEGORIES, ContactsService)


@pytest.fixture()
def root():
    d = tempfile.mkdtemp(prefix="agent_loop_categories_")
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _svc(root):
    return ContactsService(root)


def _raw(root):
    with open(os.path.join(root, "categories.json"), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 读侧合成与形状
# ---------------------------------------------------------------------------


def test_list_synthesizes_builtins_without_disk(root):
    svc = _svc(root)
    cats = svc.list_categories()
    assert [c["name"] for c in cats] == list(BUILTIN_CATEGORIES)
    assert all(c["builtin"] and c["count"] == 0 for c in cats)
    # 读侧合成**不写盘**：没发生过任何操作就不该有文件
    assert not os.path.exists(os.path.join(root, "categories.json"))


def test_custom_order_after_builtins(root):
    svc = _svc(root)
    svc.create_category("仇人名录")
    svc.create_category("重点关注")
    names = [c["name"] for c in svc.list_categories()]
    assert names == list(BUILTIN_CATEGORIES) + ["仇人名录", "重点关注"]


# ---------------------------------------------------------------------------
# 建 / 删 / 校验
# ---------------------------------------------------------------------------


def test_create_rejects_reserved_and_duplicate(root):
    svc = _svc(root)
    for bad in ("道侣", "全部", "好友", "", "  ", "一二三四五六七八九十一二三"):
        with pytest.raises(ValueError):
            svc.create_category(bad)
    svc.create_category("仇人名录")
    with pytest.raises(ValueError):
        svc.create_category("仇人名录")


def test_delete_custom_only(root):
    svc = _svc(root)
    svc.add_category_members("仇人", [{"npc_id": "甲"}])   # 内置分类物化落盘
    with pytest.raises(ValueError):
        svc.delete_category("仇人")
    svc.create_category("仇人名录")
    assert svc.delete_category("仇人名录")["deleted"] is True
    assert svc.delete_category("仇人名录")["deleted"] is False   # 幂等
    assert "仇人名录" not in [c["name"] for c in svc.list_categories()]


# ---------------------------------------------------------------------------
# 成员增删与墓碑
# ---------------------------------------------------------------------------


def test_add_member_persists_and_idempotent(root):
    svc = _svc(root)
    r = svc.add_category_members("道侣", [{"npc_id": "李秋水", "unit_id": "AAA111"}])
    assert r["added"] == 1 and r["count"] == 1
    r2 = svc.add_category_members("道侣", [{"npc_id": "李秋水"}])
    assert r2["added"] == 0 and r2["count"] == 1
    cats = {c["name"]: c for c in svc.list_categories()}
    m = cats["道侣"]["members"][0]
    assert m["unit_id"] == "AAA111" and m["source"] == "manual"
    assert _raw(root)["categories"][0]["name"] == "道侣"


def test_remove_writes_tombstone_and_readd_clears_it(root):
    svc = _svc(root)
    svc.add_category_members("仇人", [{"npc_id": "甲"}, {"npc_id": "乙"}])
    r = svc.remove_category_member("仇人", "甲")
    assert r["removed"] is True
    cats = {c["name"]: c for c in svc.list_categories()}
    assert [t["npc_id"] for t in cats["仇人"]["removed"]] == ["甲"]
    # 再删一次：幂等（removed False，但墓碑不重复）
    r2 = svc.remove_category_member("仇人", "甲")
    assert r2["removed"] is False
    cats = {c["name"]: c for c in svc.list_categories()}
    assert len(cats["仇人"]["removed"]) == 1
    # 任何路径重新加入 = 销墓碑
    svc.add_category_members("仇人", [{"npc_id": "甲"}])
    cats = {c["name"]: c for c in svc.list_categories()}
    assert cats["仇人"]["removed"] == []


# ---------------------------------------------------------------------------
# 导入三分：静默拉入 / 跳过 / 墓碑待确认
# ---------------------------------------------------------------------------


def test_import_three_way(root):
    svc = _svc(root)
    # 先让玩家删过"甲"（建墓碑）
    svc.add_category_members("仇人", [{"npc_id": "甲"}])
    svc.remove_category_member("仇人", "甲")
    out = svc.import_category_members("仇人", [
        {"npc_id": "甲"},                    # 有墓碑、未批准 → need_confirm
        {"npc_id": "乙", "unit_id": "B2"},   # 从未操作 → 静默拉入
        {"npc_id": "丙"},                    # 同上
    ])
    assert out["added"] == ["乙", "丙"]
    assert [x["npc_id"] for x in out["need_confirm"]] == ["甲"]
    assert out["skipped"] == 0
    cats = {c["name"]: c for c in svc.list_categories()}
    assert "甲" not in [m["npc_id"] for m in cats["仇人"]["members"]]
    assert cats["仇人"]["members"][0]["source"] == "import"

    # 第二次调用带 confirm：批准的拉入并销墓碑；没批的继续待确认
    out2 = svc.import_category_members("仇人", [{"npc_id": "甲"}], confirm=["甲"])
    assert out2["added"] == ["甲"] and out2["need_confirm"] == []
    cats = {c["name"]: c for c in svc.list_categories()}
    assert cats["仇人"]["removed"] == []

    # 已是成员 → skipped（一个字节不多）
    out3 = svc.import_category_members("仇人", [{"npc_id": "甲"}])
    assert out3["added"] == [] and out3["skipped"] == 1 and out3["changed"] is False


def test_import_missing_custom_category_raises(root):
    svc = _svc(root)
    with pytest.raises(ValueError):
        svc.import_category_members("不存在", [{"npc_id": "甲"}])


# ---------------------------------------------------------------------------
# categories_of（AI 注入读侧）
# ---------------------------------------------------------------------------


def test_categories_of(root):
    svc = _svc(root)
    svc.add_category_members("仇人", [{"npc_id": "甲"}])
    svc.create_category("重点关注")
    svc.add_category_members("重点关注", [{"npc_id": "甲"}])
    assert svc.categories_of("甲") == ["仇人", "重点关注"]
    assert svc.categories_of("乙") == []
    assert svc.categories_of("") == []


# ---------------------------------------------------------------------------
# 未定档闸（与 contacts.json 同一套事故教训）
# ---------------------------------------------------------------------------


def test_world_gate(root):
    svc = ContactsService(root, require_world=True)
    assert svc.list_categories() == []          # 拒绝回答（空表 ≠ 没有）
    assert svc.blocked
    with pytest.raises(ValueError):
        svc.create_category("仇人名录")
    svc.set_world("P123")
    svc.create_category("仇人名录")
    assert [c["name"] for c in svc.list_categories()][-1] == "仇人名录"
