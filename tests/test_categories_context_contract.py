"""分类名录 → AI 上下文注入的契约测试（12-10 通讯录分类功能）

三层各钉一段链路，删掉任何一环都会红：
  ① `SystemPrompt.format_l1_context` 认 `raw["player_tags"]` 并成文「玩家名录」段；
  ② `DialogueAgent._pre_step` 经装配层 provider 把名录写进 raw（端到端，账本可见）；
  ③ 装配接线字面（server / agent_loop）—— 这类"删了也不报错"的注册行按 DEV_RULES §二钉死。
"""

from __future__ import annotations

import asyncio
import os
import re

from agent_loop.agent.dialogue_agent import DialogueAgent
from agent_loop.agent.system_prompt import SystemPrompt
from agent_loop.llm.echo_client import EchoLlmClient
from agent_loop.session.session import Session
from agent_loop.transport.bridge import StubGameBridge

NPC = "林婉清"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_PKG = os.path.dirname(HERE)


def _seed_raw():
    return {"realm": "金丹", "sect": "化神殿", "now": {"year": 1, "month": 6, "text": "1年6月"},
            "player": {"name": "韩立", "relation": "相识", "intim": 10}}


# ---------------------------------------------------------------------------
# ① 段成文
# ---------------------------------------------------------------------------


def test_player_tags_segment_text():
    sp = SystemPrompt.instance()
    raw = _seed_raw()
    raw["player_tags"] = ["仇人", "重点关注"]
    segs = sp.format_l1_context(NPC, raw, roster=[], scope=NPC)
    assert "player_tags" in segs
    txt = segs["player_tags"]
    assert "仇人" in txt and "重点关注" in txt
    assert sp.ctx_label("player_tags") == "玩家名录"


def test_no_tags_empty_segment():
    """不在任何名录 = 段为空（差分不发；"有→无"方向靠文本变化通知，空段本身即撤发信号）。"""
    sp = SystemPrompt.instance()
    segs = sp.format_l1_context(NPC, _seed_raw(), roster=[], scope=NPC)
    assert segs.get("player_tags", "") == ""


# ---------------------------------------------------------------------------
# ② 端到端：provider → 账本里的「玩家名录」段
# ---------------------------------------------------------------------------


def _ctx_texts(agent):
    out = []
    for ev in agent.session.log:
        if ev.get("type") != "user/message":
            continue
        src = (ev.get("data") or {}).get("source") or {}
        if src.get("plugin") != "@python-harness/system-prompt":
            continue
        c = (ev.get("data") or {}).get("content") or []
        if c and isinstance(c[0], dict) and c[0].get("type") == "text":
            out.append(c[0]["text"])
    return out


def test_tags_provider_flows_into_ledger():
    from agent_loop.transport.bridge import StubGameBridge as _B
    bridge = _B()
    bridge.seed_unit(NPC, {"realm": "金丹", "sect": "化神殿", "pos": "永宁州",
                           "now": {"year": 1, "month": 6, "text": "1年6月"},
                           "player": {"name": "韩立", "relation": "相识", "intim": 10}})
    sess = Session(id=NPC, header={"id": NPC})
    agent = DialogueAgent(session=sess, system_prompt=SystemPrompt.instance(),
                          llm=EchoLlmClient(), bridge=bridge)
    called = []

    def tags(nid):
        called.append(nid)
        return ["仇人"]

    agent.tags_provider = tags
    agent.send("你好")
    asyncio.run(agent.run_until_idle())
    assert called == [NPC]
    joined = "\n".join(_ctx_texts(agent))
    assert "玩家名录" in joined and "仇人" in joined


def test_no_provider_no_segment():
    """provider 未挂（测试/chat_cli/老装配）→ raw 不写键、段不出现，行为与改动前一致。"""
    bridge = StubGameBridge()
    bridge.seed_unit(NPC, {"realm": "金丹", "sect": "化神殿", "pos": "永宁州",
                           "now": {"year": 1, "month": 6, "text": "1年6月"}})
    sess = Session(id=NPC + "2", header={"id": NPC})
    agent = DialogueAgent(session=sess, system_prompt=SystemPrompt.instance(),
                          llm=EchoLlmClient(), bridge=bridge)
    agent.send("你好")
    asyncio.run(agent.run_until_idle())
    assert "玩家名录" not in "\n".join(_ctx_texts(agent))


# ---------------------------------------------------------------------------
# ③ 装配接线字面
# ---------------------------------------------------------------------------


def _read(*parts):
    with open(os.path.join(ROOT_PKG, *parts), encoding="utf-8") as f:
        return f.read()


def test_assembly_wiring_is_literal():
    server = _read("scripts", "server.py")
    assert re.search(r"loop\.contact_tags\s*=\s*contacts\.categories_of", server), \
        "装配层没把名录 provider 挂到管家 —— AI 永远看不到玩家分类"
    loop_src = _read("agent_loop.py")
    assert re.search(r"agent\.tags_provider\s*=\s*self\.contact_tags", loop_src), \
        "管家没把 provider 透传给 DialogueAgent"
