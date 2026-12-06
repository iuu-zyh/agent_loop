"""工具注册表的**接线点**契约：一个工具会在哪些地方被消费，各分支怎么走。

本文件不锁源码字面量，钉的是**行为**：
  A. 内置 10 工具的派生视图与既有单一来源逐字一致（零行为变化）；
  B. 注册一份扩展 spec，它**自动**出现在每一个消费点（工具表/忙碌闸/群聊闸/结构校验/
     身份注入/保留键/渲染/目录/执行路由）——这正是"新增工具只改一个文件"的保证；
  C. 扩展工具穿过真实 DialogueAgent 回合的各闸门分支（忙碌拦动作、群聊默认 block、
     本地 executor 执行、身份注入到达执行器、渲染进账本）。

每条都对应一个"漏接就静默出错"的接线点；变异验证见 scripts/dev/mutate_check_tool_registry.py。
"""
from __future__ import annotations

import asyncio
import os
import shutil
import tempfile

import pytest

from agent_loop.tools import schemas, unit_refs, catalog, text_render
from agent_loop.tools.registry import (
    REGISTRY, ToolSpec, READONLY, ACTION, ROOM_DIRECT, ROOM_BLOCK, ROOM_PROPOSAL,
)


@pytest.fixture(autouse=True)
def _fresh_registry():
    """每个用例前后重置注册表，避免扩展工具污染其它用例。"""
    REGISTRY.reset_for_test()
    REGISTRY.ensure_loaded()
    yield
    REGISTRY.reset_for_test()
    REGISTRY.ensure_loaded()


def _dice_spec(order=100, **kw):
    schema = {"type": "function", "function": {
        "name": "x_dice", "description": "掷骰子（演示扩展工具）",
        "parameters": {"type": "object",
                       "properties": {"sides": {"type": "integer", "minimum": 2}},
                       "required": [], "additionalProperties": False}}}
    defaults = dict(name="x_dice", schema=schema, kind=READONLY, order=order,
                    renderer=lambda args, data: f"掷{data['sides']}面骰得{data['roll']}点。",
                    executor=lambda ctx, args: {"success": True,
                                                "data": {"sides": int(args.get("sides", 6)), "roll": 3}})
    defaults.update(kw)
    return ToolSpec(**defaults)


def _gift_spec(order=101, **kw):
    schema = {"type": "function", "function": {
        "name": "x_gift", "description": "演示动作扩展工具",
        "parameters": {"type": "object",
                       "properties": {"target": {"type": "string"},
                                      "op": {"type": "string", "enum": ["give"]}},
                       "required": ["op"], "additionalProperties": False}}}
    defaults = dict(name="x_gift", schema=schema, kind=ACTION, order=order,
                    person_args=(("target", "target_id"),),
                    unlisted_reason="演示动作工具，暂不进侧边栏（需玩家指定对象与物品）。")
    defaults.update(kw)
    return ToolSpec(**defaults)


# ══════════════════════════════════════════════════════════════════
# A. 内置零行为变化：派生视图 == 既有单一来源
# ══════════════════════════════════════════════════════════════════

def test_builtin_order_matches_schemas():
    assert REGISTRY.tool_order() == schemas.TOOL_ORDER


def test_builtin_kind_partition_matches():
    assert REGISTRY.readonly_tools() == schemas.READONLY_TOOLS
    assert REGISTRY.action_tools() == schemas.ACTION_TOOLS


def test_builtin_person_args_match_unit_refs():
    assert REGISTRY.person_args() == unit_refs.PERSON_ARGS
    assert REGISTRY.reserved_arg_keys() == unit_refs.RESERVED_ARG_KEYS


def test_builtin_schema_is_same_object_not_copy():
    # 注册表是聚合视图，不是第二份真相：schema 必须是 schemas 里那个对象本身。
    for n in schemas.TOOL_ORDER:
        assert REGISTRY.schema_map()[n] is schemas._ALL_MAP[n]


def test_builtin_renderer_is_same_function():
    for n in schemas.TOOL_ORDER:
        assert REGISTRY.renderer(n) is text_render._RENDERERS.get(n)


def test_builtin_room_policy_proposal_only_for_four():
    proposal = {n for n in schemas.TOOL_ORDER if REGISTRY.room_policy(n) == ROOM_PROPOSAL}
    assert proposal == {"social_relation", "economy_item", "item_acquire", "trade"}
    # movement / world_ai_action 刻意 direct（见 room_flow 注释：位移无合意、C# 拒非玩家）
    assert REGISTRY.room_policy("movement") == ROOM_DIRECT
    assert REGISTRY.room_policy("world_ai_action") == ROOM_DIRECT


def test_builtin_settle_and_post_hooks_wired():
    # 两个散落特判收编为钩子：social_relation 的捎话投递（settle）、movement 置脏（post）。
    assert REGISTRY.settle("social_relation") is not None
    assert REGISTRY.post_execute("movement") is not None
    assert REGISTRY.settle("movement") is None
    assert REGISTRY.post_execute("social_relation") is None


# ══════════════════════════════════════════════════════════════════
# B. 扩展工具注册一份 spec → 自动接好每个消费点
# ══════════════════════════════════════════════════════════════════

def test_extension_appears_in_tool_table_and_order():
    REGISTRY.register(_dice_spec())
    assert "x_dice" in REGISTRY.tool_order()
    assert REGISTRY.tool_order()[-1] == "x_dice"          # 扩展排内置之后
    assert schemas.get_tool_by_name("x_dice") is not None  # 结构校验/模型可见


def test_extension_kind_drives_busy_gate():
    REGISTRY.register(_dice_spec())                       # 只读
    REGISTRY.register(_gift_spec())                       # 动作
    assert "x_dice" not in REGISTRY.action_tools()        # 忙碌时放行
    assert "x_gift" in REGISTRY.action_tools()            # 忙碌时拦


def test_extension_action_defaults_to_room_block():
    REGISTRY.register(_gift_spec())                       # 未声明 room_policy
    assert REGISTRY.room_policy("x_gift") == ROOM_BLOCK   # 保守默认，绝不绕过同意
    # 显式声明 direct 才放开
    REGISTRY.register(_gift_spec(name="x_gift2", order=102, room_policy=ROOM_DIRECT))
    assert REGISTRY.room_policy("x_gift2") == ROOM_DIRECT


def test_extension_readonly_defaults_to_room_direct():
    REGISTRY.register(_dice_spec())
    assert REGISTRY.room_policy("x_dice") == ROOM_DIRECT


def test_unknown_tool_room_policy_is_block():
    assert REGISTRY.room_policy("no_such_tool") == ROOM_BLOCK


def test_extension_person_args_and_reserved_keys():
    REGISTRY.register(_gift_spec())
    assert REGISTRY.person_args()["x_gift"] == (("target", "target_id"),)
    assert "target_id" in REGISTRY.reserved_arg_keys()


def test_extension_reserved_key_stripped_in_turn():
    # 钉住 dialogue_agent 真的把注册表保留键喂给 strip_reserved_args。
    # 用一个**只属于扩展工具**的注入键 recipient_id（不在内置 RESERVED_ARG_KEYS 里）：
    # 若保留键回退到内置表，这个键就漏抹 —— 模型自带的伪造 id 会压过名字（静默错人）。
    seen = {}
    def exec_capture(ctx, args):
        seen.update(args)
        return {"success": True, "data": {"op": args.get("op")}}
    schema = {"type": "function", "function": {
        "name": "x_send", "description": "演示扩展动作",
        "parameters": {"type": "object",
                       "properties": {"recipient": {"type": "string"},
                                      "op": {"type": "string", "enum": ["send"]}},
                       "required": ["op"], "additionalProperties": False}}}
    REGISTRY.register(ToolSpec(name="x_send", schema=schema, kind=ACTION, order=103,
                               person_args=(("recipient", "recipient_id"),),
                               executor=exec_capture, room_policy=ROOM_DIRECT,
                               unlisted_reason="演示扩展动作，暂不进侧边栏。"))
    assert "recipient_id" not in unit_refs.RESERVED_ARG_KEYS   # 前提：内置表没有它
    from agent_loop.agent_loop import AgentLoop
    from agent_loop.transport.bridge import StubGameBridge, RoutingGameBridge
    from agent_loop.llm.stub_client import StubLlmClient
    root = os.path.join(tempfile.gettempdir(), "agent_loop_reg_test_strip")
    shutil.rmtree(root, ignore_errors=True)
    calls = {"n": 0}
    def llm_fn(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"text": "", "tool_calls": [{"id": "c1", "name": "x_send",
                                                "arguments": {"op": "send", "recipient": "张三",
                                                              "recipient_id": "FORGED"}}]}
        return {"text": "好了。", "tool_calls": []}
    AgentLoop.reset_for_test(storage_root=root, bridge=RoutingGameBridge(StubGameBridge()),
                             llm=StubLlmClient(fn=llm_fn))
    agent = AgentLoop().create("林婉清")
    agent.send("发给张三")
    asyncio.run(agent.run_until_idle())
    assert seen.get("recipient_id") != "FORGED", "扩展工具独有的注入键没有被抹掉（保留键没来自注册表）"


def test_extension_loaded_into_system_prompt():
    # 钉住 system_prompt 真的从注册表装工具表（扩展工具对模型可见）。
    from agent_loop.agent.system_prompt import SystemPrompt
    REGISTRY.register(_dice_spec())
    SystemPrompt.reset_for_test()
    sp = SystemPrompt.instance()
    asm = sp.assemble(scope=None)
    names = [t["function"]["name"] for t in asm["tools"]]
    assert "x_dice" in names, "扩展工具没有进模型工具表"


def test_extension_shape_error_auto_wired():
    REGISTRY.register(_dice_spec())
    assert schemas.shape_error("x_dice", {"sides": 6}) == ""        # 合格放行
    # 缺必填（x_gift.op）→ 拦
    REGISTRY.register(_gift_spec())
    assert "op" in schemas.shape_error("x_gift", {})


def test_extension_renderer_auto_wired():
    REGISTRY.register(_dice_spec())
    out = text_render.render("x_dice", {}, {"success": True, "data": {"sides": 6, "roll": 3}})
    assert out == "掷6面骰得3点。"
    # 无渲染器的扩展工具回退 JSON（不报错）
    REGISTRY.register(_gift_spec())
    out2 = text_render.render("x_gift", {}, {"success": True, "data": {"op": "give"}})
    assert out2 is None                                  # None → 调用方回退 json.dumps


def test_extension_catalog_auto_wired():
    item = {"key": "dice", "title": "掷个骰子", "sub": "x_dice", "mode": "send",
            "say": "掷个骰子助助兴。", "tool": "x_dice", "arg": "", "argval": "", "fills": ""}
    REGISTRY.register(_dice_spec(catalog=(item,)))
    assert any(it.get("tool") == "x_dice" for it in catalog.rows())
    payload = catalog.payload()
    assert any(g["key"] == "extension" for g in payload["groups"])
    # 覆盖对账：x_dice 已列出、x_gift 写了不展示理由 → 无问题
    REGISTRY.register(_gift_spec())
    assert catalog.coverage_problems(REGISTRY.tool_order()) == []


def test_extension_without_catalog_or_reason_is_flagged():
    REGISTRY.register(_gift_spec(unlisted_reason=""))    # 既没目录也没理由
    probs = catalog.coverage_problems(REGISTRY.tool_order())
    assert any("x_gift" in p for p in probs)


def test_duplicate_registration_rejected():
    REGISTRY.register(_dice_spec())
    with pytest.raises(ValueError):
        REGISTRY.register(_dice_spec())


def test_invalid_kind_rejected():
    with pytest.raises(ValueError):
        _dice_spec(kind="weird")


# ══════════════════════════════════════════════════════════════════
# C. 扩展工具穿越真实回合的各闸门分支
# ══════════════════════════════════════════════════════════════════

def _result_texts(agent):
    out = []
    for ev in agent.session.log:
        if ev.get("type") == "tool/result":
            for b in (ev.get("data", {}).get("message", {}) or {}).get("content", []):
                if isinstance(b, dict) and b.get("type") == "tool-result":
                    for c in b.get("content", []):
                        if isinstance(c, dict) and c.get("type") == "text":
                            out.append((c.get("text", ""), bool(b.get("isError"))))
    return out


def _run_turn(tool_name, arguments, *, busy=False, bridge=None, llm_calls=None, seed=None):
    from agent_loop.agent_loop import AgentLoop
    from agent_loop.transport.bridge import StubGameBridge, RoutingGameBridge
    from agent_loop.llm.stub_client import StubLlmClient
    root = os.path.join(tempfile.gettempdir(), "agent_loop_reg_test_" + tool_name)
    shutil.rmtree(root, ignore_errors=True)
    bridge = bridge or StubGameBridge()
    if seed:
        for n, p in seed.items():
            bridge.seed_unit(n, p)
    calls = {"n": 0}
    def llm_fn(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"text": "", "tool_calls": [{"id": "c1", "name": tool_name, "arguments": arguments}]}
        return {"text": "好了。", "tool_calls": []}
    AgentLoop.reset_for_test(storage_root=root, bridge=RoutingGameBridge(bridge),
                             llm=StubLlmClient(fn=llm_fn))
    loop = AgentLoop()
    agent = loop.create("林婉清")
    if busy:
        agent.speech_only_turn = True
    agent.send("试试")
    asyncio.run(agent.run_until_idle())
    return agent


def test_extension_readonly_executes_and_renders_in_turn():
    REGISTRY.register(_dice_spec())
    agent = _run_turn("x_dice", {"sides": 6})
    texts = _result_texts(agent)
    assert any("掷6面骰得3点" in t and not err for t, err in texts)


def test_extension_action_blocked_when_busy():
    REGISTRY.register(_gift_spec())
    agent = _run_turn("x_gift", {"op": "give", "target": "张三"}, busy=True)
    texts = _result_texts(agent)
    assert any(err and "不能发起行动" in t for t, err in texts)


def test_extension_readonly_allowed_when_busy():
    REGISTRY.register(_dice_spec())
    agent = _run_turn("x_dice", {"sides": 6}, busy=True)
    texts = _result_texts(agent)
    assert any("掷6面骰得3点" in t and not err for t, err in texts)   # 只读忙碌仍放行


def test_extension_person_id_injected_to_executor():
    seen = {}
    def exec_capture(ctx, args):
        seen.update(args)
        return {"success": True, "data": {"op": args.get("op")}}
    REGISTRY.register(_gift_spec(executor=exec_capture, room_policy=ROOM_DIRECT))
    from agent_loop.agent_loop import AgentLoop
    from agent_loop.transport.bridge import StubGameBridge, RoutingGameBridge
    from agent_loop.llm.stub_client import StubLlmClient
    root = os.path.join(tempfile.gettempdir(), "agent_loop_reg_test_id")
    shutil.rmtree(root, ignore_errors=True)
    calls = {"n": 0}
    def llm_fn(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"text": "", "tool_calls": [{"id": "c1", "name": "x_gift",
                                                "arguments": {"op": "give", "target": "张三"}}]}
        return {"text": "好了。", "tool_calls": []}
    AgentLoop.reset_for_test(storage_root=root, bridge=RoutingGameBridge(StubGameBridge()),
                             llm=StubLlmClient(fn=llm_fn))
    agent = AgentLoop().create("林婉清")
    agent.unit_id_map["张三"] = "Zs1234"
    agent.send("送张三")
    asyncio.run(agent.run_until_idle())
    assert seen.get("target_id") == "Zs1234"
    assert seen.get("initiator") == "林婉清"


def test_extension_room_gate_blocks_action():
    from agent_loop.room.room_flow import judge_proposal
    REGISTRY.register(_gift_spec())
    v, k, t = judge_proposal("x_gift", {"op": "give", "target": "张三"},
                             caller="林婉清", members=["林婉清", "张三"],
                             proposals={}, room_id="r1")
    assert v == "block"


def test_builtin_movement_still_passes_room_gate():
    from agent_loop.room.room_flow import judge_proposal
    v, _, _ = judge_proposal("movement", {"op": "teleport"},
                             caller="林婉清", members=["林婉清", "张三"],
                             proposals={}, room_id="r1")
    assert v == "pass"


def test_builtin_inspect_unit_full_turn_unchanged():
    agent = _run_turn("inspect_unit", {"target": "张三"},
                      seed={"张三": {"realm": "筑基", "sect": "七星阁", "pos": "永宁州"}})
    texts = _result_texts(agent)
    assert any("张三" in t and not err for t, err in texts)