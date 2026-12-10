"""分类名录 RPC 路由测试（list/create/delete/add/remove/import + world_known 闸）

与 test_contacts_rpc.py 同一套轻量 hub（loop 替身带 world_id；contact 路由不碰其余）。
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
import types

from agent_loop.storage.contacts_store import BUILTIN_CATEGORIES, ContactsService
from agent_loop.transport.ws_channel import ChatHub


def _make_hub(svc):
    loop = types.SimpleNamespace(world_id="", player_name=None)
    return ChatHub(loop=loop, ws=None, contact_service=svc)


def test_category_rpc_roundtrip():
    root = tempfile.mkdtemp(prefix="agent_loop_cat_rpc_")
    try:
        hub = _make_hub(ContactsService(root))

        async def scenario():
            out = await hub.handle_request("list_categories", {})
            assert [c["name"] for c in out["categories"]] == list(BUILTIN_CATEGORIES)
            assert out["world_known"] is True

            assert (await hub.handle_request("create_category", {"name": "仇人名录"}))["created"] is True
            assert (await hub.handle_request("add_category_members", {
                "name": "仇人名录",
                "items": [{"npc_id": "甲", "unit_id": "A1"}, {"npc_id": "乙"}],
            }))["added"] == 2
            listed = (await hub.handle_request("list_categories", {}))["categories"]
            cat = [c for c in listed if c["name"] == "仇人名录"][0]
            assert cat["count"] == 2 and cat["members"][0]["unit_id"] == "A1"

            assert (await hub.handle_request("remove_category_member",
                                            {"name": "仇人名录", "npc_id": "甲"}))["removed"] is True
            imp = await hub.handle_request("import_category_members", {
                "name": "仇人名录",
                "candidates": [{"npc_id": "甲"}, {"npc_id": "丙"}],
            })
            assert imp["added"] == ["丙"]
            assert [x["npc_id"] for x in imp["need_confirm"]] == ["甲"]
            imp2 = await hub.handle_request("import_category_members", {
                "name": "仇人名录",
                "candidates": [{"npc_id": "甲"}],
                "confirm": ["甲"],
            })
            assert imp2["added"] == ["甲"]

            assert (await hub.handle_request("delete_category",
                                             {"name": "仇人名录"}))["deleted"] is True
            names = [c["name"] for c in (await hub.handle_request("list_categories", {}))["categories"]]
            assert "仇人名录" not in names

        asyncio.run(scenario())
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_category_rpc_errors_surface():
    """保留名/内置删除/缺参 —— 报错经 RPC 层转 ok:false（C# 侧 RpcOk 判 data/ok 与 error）。"""
    root = tempfile.mkdtemp(prefix="agent_loop_cat_rpc_err_")
    try:
        hub = _make_hub(ContactsService(root))

        async def scenario():
            for method, params in (
                ("create_category", {"name": "道侣"}),
                ("delete_category", {"name": "师傅"}),
                ("add_category_members", {"name": "道侣", "items": "不是数组"}),
                ("import_category_members", {"name": "道侣"}),
                ("remove_category_member", {"name": "道侣", "npc_id": " "}),
            ):
                try:
                    await hub.handle_request(method, params)
                    assert False, f"{method} 应报错"
                except ValueError:
                    pass

        asyncio.run(scenario())
    finally:
        shutil.rmtree(root, ignore_errors=True)
