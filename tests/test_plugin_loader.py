"""插件发现/加载的**接线点**契约（接口层三期）。

钉的是行为：显式启用、失败隔离、版本闸、留痕、自动加载进模型工具表、真实回合执行。
每条对应一个"漏接就静默出错"的点；判据是行为不是源码字面量。
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

from agent_loop.tools.registry import REGISTRY, ToolSpec, READONLY, ACTION
from agent_loop.config import plugin_loader


def _make_plugin(root: Path, pid: str, entry_src: str, *, api=1, version="1.0",
                 manifest_extra=None, entry_name="entry.py"):
    d = root / pid
    d.mkdir(parents=True, exist_ok=True)
    mf = {"id": pid, "version": version, "api_version": api, "entry": entry_name}
    if manifest_extra:
        mf.update(manifest_extra)
    (d / "plugin.json").write_text(json.dumps(mf), encoding="utf-8")
    (d / entry_name).write_text(entry_src, encoding="utf-8")
    return d


_DICE_ENTRY = '''
from agent_loop.tools.registry import ToolSpec, READONLY
def register(host):
    schema={"type":"function","function":{"name":"x_dice","description":"掷骰子",
      "parameters":{"type":"object","properties":{"sides":{"type":"integer"}},
                    "required":[],"additionalProperties":False}}}
    host.register_tool(ToolSpec(name="x_dice",schema=schema,kind=READONLY,
        executor=lambda ctx,args:{"success":True,"data":{"sides":args.get("sides",6),"roll":3}},
        renderer=lambda args,data:f"掷{data['sides']}面骰得{data['roll']}点。",order=100))
'''


@pytest.fixture(autouse=True)
def _fresh():
    REGISTRY.reset_for_test()
    plugin_loader.reset_for_test()
    yield
    REGISTRY.reset_for_test()
    plugin_loader.reset_for_test()


@pytest.fixture
def plugin_root():
    root = Path(tempfile.mkdtemp(prefix="al_plugin_test_"))
    yield root
    shutil.rmtree(root, ignore_errors=True)


def test_enabled_plugin_loads_and_registers(plugin_root):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_dice"], root=plugin_root)
    assert loaded == ["x_dice"]
    assert "x_dice" in REGISTRY.tool_order()
    assert REGISTRY.executor("x_dice") is not None


def test_unenabled_plugin_not_loaded(plugin_root):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=[], root=plugin_root)
    assert loaded == []
    assert "x_dice" not in REGISTRY.tool_order()


def test_failing_plugin_isolated(plugin_root):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    _make_plugin(plugin_root, "x_bad", "def register(host):\n    raise RuntimeError('boom')\n")
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_bad", "x_dice"], root=plugin_root)
    # 坏插件被隔离，好插件照常加载，内置不受影响
    assert loaded == ["x_dice"]
    assert "x_bad" not in REGISTRY.tool_order()
    assert len([n for n in REGISTRY.tool_order() if not n.startswith("x_")]) == 10


def test_broken_entry_syntax_isolated(plugin_root):
    # entry.py 语法错误 → exec_module 抛 → 必须被隔离（不拖垮好插件/内置）
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    _make_plugin(plugin_root, "x_syntax", "def register(host:\n    pass\n")   # 语法错
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_syntax", "x_dice"], root=plugin_root)
    assert loaded == ["x_dice"]
    assert "x_syntax" not in REGISTRY.tool_order()


def test_api_version_mismatch_rejected(plugin_root):
    _make_plugin(plugin_root, "x_old", _DICE_ENTRY, api=99)
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_old"], root=plugin_root)
    assert loaded == []
    assert "x_dice" not in REGISTRY.tool_order()


def test_manifest_id_must_match_dir(plugin_root):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY, manifest_extra={"id": "other"})
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_dice"], root=plugin_root)
    assert loaded == []


def test_missing_entry_rejected(plugin_root):
    d = plugin_root / "x_noentry"
    d.mkdir()
    (d / "plugin.json").write_text(json.dumps(
        {"id": "x_noentry", "version": "1.0", "api_version": 1, "entry": "nope.py"}), encoding="utf-8")
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_noentry"], root=plugin_root)
    assert loaded == []


def test_missing_register_fn_rejected(plugin_root):
    _make_plugin(plugin_root, "x_noreg", "x = 1\n")
    loaded = plugin_loader.load_enabled(REGISTRY, enabled=["x_noreg"], root=plugin_root)
    assert loaded == []


def test_loaded_trace_recorded(plugin_root):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY, version="2.3")
    plugin_loader.load_enabled(REGISTRY, enabled=["x_dice"], root=plugin_root)
    assert "x_dice" in plugin_loader.LOADED
    rec = plugin_loader.LOADED["x_dice"]
    assert rec["version"] == "2.3"
    assert rec["sha256"]
    assert rec["path"]


def test_idempotent_no_double_load(plugin_root):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    plugin_loader.load_enabled(REGISTRY, enabled=["x_dice"], root=plugin_root)
    # 第二次再调不会重复注册（重复注册会抛异常被隔离）
    loaded2 = plugin_loader.load_enabled(REGISTRY, enabled=["x_dice"], root=plugin_root)
    assert loaded2 == []   # 已加载，跳过
    assert REGISTRY.tool_order().count("x_dice") == 1


def _patch_config_enabled(monkeypatch, ids):
    # 让 load_enabled 缺省读到指定的 enabled 列表（模拟 config.plugins.enabled）
    import agent_loop.config.config_loader as cl
    monkeypatch.setattr(cl, "load_config", lambda: {"plugins": {"enabled": ids}})


def test_auto_load_via_registry_ensure_loaded(plugin_root, monkeypatch):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    monkeypatch.setattr(plugin_loader, "plugins_root", lambda: plugin_root)
    _patch_config_enabled(monkeypatch, ["x_dice"])
    REGISTRY.reset_for_test()
    REGISTRY.ensure_loaded()
    assert "x_dice" in REGISTRY.tool_order()


def test_plugin_tool_in_model_table(plugin_root, monkeypatch):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    from agent_loop.agent.system_prompt import SystemPrompt
    monkeypatch.setattr(plugin_loader, "plugins_root", lambda: plugin_root)
    _patch_config_enabled(monkeypatch, ["x_dice"])
    REGISTRY.reset_for_test()
    SystemPrompt.reset_for_test()
    asm = SystemPrompt.instance().assemble(scope=None)
    names = [t["function"]["name"] for t in asm["tools"]]
    assert "x_dice" in names


def test_plugin_tool_executes_in_real_turn(plugin_root, monkeypatch):
    _make_plugin(plugin_root, "x_dice", _DICE_ENTRY)
    from agent_loop.agent_loop import AgentLoop
    from agent_loop.transport.bridge import StubGameBridge, RoutingGameBridge
    from agent_loop.llm.stub_client import StubLlmClient
    from agent_loop.agent.system_prompt import SystemPrompt
    monkeypatch.setattr(plugin_loader, "plugins_root", lambda: plugin_root)
    _patch_config_enabled(monkeypatch, ["x_dice"])
    REGISTRY.reset_for_test()
    SystemPrompt.reset_for_test()
    sess = os.path.join(tempfile.gettempdir(), "al_plugin_turn_test")
    shutil.rmtree(sess, ignore_errors=True)
    calls = {"n": 0}
    def llm_fn(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"text": "", "tool_calls": [{"id": "d1", "name": "x_dice", "arguments": {"sides": 6}}]}
        return {"text": "三点。", "tool_calls": []}
    AgentLoop.reset_for_test(storage_root=sess, bridge=RoutingGameBridge(StubGameBridge()),
                             llm=StubLlmClient(fn=llm_fn))
    agent = AgentLoop().create("林婉清")
    agent.send("掷骰子")
    import asyncio
    asyncio.run(agent.run_until_idle())
    ok = False
    for ev in agent.session.log:
        if ev.get("type") == "tool/result":
            for b in (ev.get("data", {}).get("message", {}) or {}).get("content", []):
                if isinstance(b, dict) and b.get("type") == "tool-result":
                    for c in b.get("content", []):
                        if isinstance(c, dict) and "掷6面骰得3点" in c.get("text", ""):
                            ok = True
    assert ok
    shutil.rmtree(sess, ignore_errors=True)


def test_default_no_plugins_zero_regression():
    # 默认 enabled=[] → 不加载任何插件，内置 10 工具不变
    REGISTRY.reset_for_test()
    REGISTRY.ensure_loaded()
    assert len(REGISTRY.tool_order()) == 10
    assert plugin_loader.LOADED == {}