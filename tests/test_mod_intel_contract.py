"""模组情报功能的 Python 侧契约（12-11）：工具注册 / L1 段 / RPC / 装配接线字面"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import tempfile
import types

from agent_loop.storage.mod_intel_store import ModIntelService
from agent_loop.transport.ws_channel import ChatHub

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_tool_registered_and_gated():
    from agent_loop.tools.registry import REGISTRY
    from agent_loop.tools.mod_intel_tools import register_mod_intel_tool
    svc = ModIntelService(tempfile.mkdtemp(prefix="mi_tool_"))
    register_mod_intel_tool(svc, lambda: svc.enabled)
    spec = REGISTRY.get("query_mod_intel")
    assert spec is not None, "query_mod_intel 没进注册表"
    assert spec.kind == "readonly" and spec.executor is not None
    # 关着：executor 明确拒绝（工具留在表里，不破坏前缀缓存）
    svc.set_enabled(False)
    r = spec.executor({}, {})
    assert r["success"] is False and "未开启" in r["error"]
    # 开着但没扫过：也是明确 error
    svc.set_enabled(True)
    r2 = spec.executor({}, {})
    assert r2["success"] is False and "尚未扫描" in r2["error"]
    svc.save_mods([{"name": "八荒因果", "desc": "通缉与寻仇"}])
    r3 = spec.executor({}, {"mod": "因果"})
    assert r3["success"] is True and r3["data"]["mod"]["name"] == "八荒因果"


def test_mod_intel_segment_registration():
    from agent_loop.agent.system_prompt import SystemPrompt
    assert "mod_intel" in SystemPrompt._CTX_SEGMENTS
    assert SystemPrompt._CTX_LABELS["mod_intel"] == "模组志"
    i = SystemPrompt._CTX_SEGMENTS
    assert i.index("mod_intel") == i.index("player_tags") + 1, "模组志必须紧跟玩家名录"
    sp = SystemPrompt.instance()
    raw = {"now": {"text": "1年1月"}, "player": {"name": "韩立"}}
    raw["mod_intel"] = "此方天地有些外来造物：八荒因果（通缉与寻仇）。"
    segs = sp.format_l1_context("林婉清", raw, roster=[], scope="林婉清2")
    assert "八荒因果" in segs["mod_intel"]
    segs2 = sp.format_l1_context("林婉清", dict(raw), roster=[], scope="林婉清2")
    raw.pop("mod_intel")
    segs3 = sp.format_l1_context("林婉清", raw, roster=[], scope="林婉清2")
    assert segs3["mod_intel"] == "", "无键必须空段（差分撤发）"


def test_mod_intel_rpc_roundtrip():
    root = tempfile.mkdtemp(prefix="mi_rpc_")
    try:
        svc = ModIntelService(root)
        hub = ChatHub(loop=types.SimpleNamespace(world_id="", player_name=None),
                      ws=None, mod_intel_service=svc)

        async def scenario():
            out = await hub.handle_request("save_mod_intel", {"items": [
                {"name": "甲", "kind": "melon", "author": "A"},
                {"name": "乙", "kind": "game"},
            ]})
            assert out["count"] == 2
            listed = (await hub.handle_request("list_mod_intel", {}))["mods"]
            assert [m["name"] for m in listed] == ["甲", "乙"]
            # 开关同步：set_config 开了 read_other_mods → service.enabled 必须翻
            hub._config_service = types.SimpleNamespace(
                set_config=lambda payload: {"updated": True, "effective": "hot"},
                get_config=lambda: {"ui": {"read_other_mods": True}})
            await hub.handle_request("set_config", {"ui": {"read_other_mods": True}})
            assert svc.enabled is True
            assert "甲" in svc.summary_text()
        asyncio.run(scenario())
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_assembly_literals():
    server = _read("scripts", "server.py")
    assert re.search(r"loop\.mod_intel\s*=\s*mod_intel\.summary_text", server), \
        "装配层没把模组志 provider 挂到管家"
    assert "register_mod_intel_tool(mod_intel, lambda: mod_intel.enabled)" in server
    assert "mod_intel_service=mod_intel" in server, "ChatHub 没拿到模组情报服务"
    loop_src = _read("agent_loop.py")
    assert re.search(r"agent\.mod_intel_provider\s*=\s*self\.mod_intel", loop_src), \
        "管家没把 provider 透传给 DialogueAgent"
    da = _read("agent", "dialogue_agent.py")
    assert 'raw["mod_intel"] = _mi' in da, "回合机注入块被删"
    store = _read("config", "config_store.py")
    assert '"read_other_mods"' in store, "配置白名单没登记开关键（面板保存会整页 fail-closed）"


def test_csharp_wiring_literals():
    panel = _read("csharp", "UI", "ModIntelPanel.cs")
    assert "ModIntelScanner.Scan(_ws," in panel, "确认后的扫描接线被删"
    assert '"read_other_mods"' in panel, "开关键名漂移（与 config_store 白名单成对）"
    assert "list_mod_intel" in panel and "save_mod_intel" not in panel, "面板只回读，上行归扫描器"
    assert "set_mod_visibility" in panel, "三态认识等级按钮的 RPC 接线被删"
    assert "AddComponent<ScrollRect>" not in panel and "AddComponent<RectMask2D>" not in panel, \
        "12-10 定案：运行时 ScrollRect+RectMask2D 在本游戏不渲染，侧栏必须纯手动摆位"
    cfg = _read("csharp", "UI", "ConfigPresenter.cs")
    assert "ModIntelPanel.Ensure(_refs.Window, ws)" in cfg, "设置面板没装配侧栏"
    scanner = _read("csharp", "intel", "ModIntelScanner.cs")
    assert "modLoadData" in scanner and "MelonLoader" in scanner
    assert "save_mod_intel" in scanner


def test_heard_is_not_known():
    """12-11 用户拍板：传闻级"听过名字"≠"知道功能"——摘要不带描述，
    工具查询也只回名字/类型；共识级才附一句话描述。"""
    import shutil
    import tempfile
    from agent_loop.storage.mod_intel_store import ModIntelService
    from agent_loop.tools.mod_intel_tools import _brief
    root = tempfile.mkdtemp(prefix="mi_heard_")
    try:
        svc = ModIntelService(root)
        svc.set_enabled(True)
        svc.save_mods([{"name": "炼妖壶", "desc": "可炼化妖兽的强大法宝，功能一二三"}])
        s = svc.summary_text()
        assert "炼妖壶" in s and "炼化妖兽" not in s, "传闻级摘要泄露了功能描述"
        b = _brief({"name": "炼妖壶", "desc": "功能", "visibility": "rumor"})
        assert "desc" not in b
        bp = _brief({"name": "炼妖壶", "desc": "功能", "visibility": "public"})
        assert bp.get("desc") == "功能"
    finally:
        shutil.rmtree(root, ignore_errors=True)
