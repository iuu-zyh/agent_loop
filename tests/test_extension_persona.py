"""使用真实Session和提示词组合，验证自动人物卡不会成为第二套记忆。"""
import asyncio
from pathlib import Path

import pytest

from agent_loop.agent_loop import AgentLoop
from agent_loop.agent.system_prompt import SystemPrompt
from agent_loop.llm.stub_client import StubLlmClient
from agent_loop.transport.bridge import StubGameBridge
from agent_loop.transport.ws_channel import ChatHub, WsServer
from agent_loop.session.extension_persona import EVENT


@pytest.fixture
def hub(tmp_path):
    loop = AgentLoop.reset_for_test(storage_root=str(tmp_path / "sessions"),
                                   bridge=StubGameBridge(), llm=StubLlmClient())
    loop.set_world("WORLD01", "玩家", "WORLD01")
    SystemPrompt.reset_for_test()
    loop.system_prompt = SystemPrompt(prompts_root=tmp_path / "prompts")
    return ChatHub(loop, WsServer(port=0))


def rpc(hub, method, **values):
    params = dict(world_id="WORLD01", npc_name="云含", unit_id="NPC01")
    params.update(values)
    return asyncio.run(hub.handle_request(method, params))


def read(hub):
    return rpc(hub, "extension_memory_read")


def commit(hub, text="谨慎记恩，遇强者先判断利害。", event="card1", state=None, **changes):
    context = read(hub)
    args = dict(memory_epoch=context["memory_epoch"], event_id=event, text=text,
                card={"core": {"traits": ["谨慎", "记恩"]}},
                expected_etag=(state or context["card_state"])["etag"])
    args.update(changes)
    return rpc(hub, "extension_persona_commit", **args)


def projection(hub):
    state = read(hub)["card_state"]
    return hub.loop.system_prompt._prompts_root / state["projection"]["path"]


def test_card_is_shared_with_original_prompt_and_not_a_chat_message(hub):
    before = read(hub)
    assert before["card_state"]["revision"] == 0
    result = commit(hub)
    assert result["recorded"] and not result["duplicate"]
    agent = hub.loop.get_any("云含")
    assert len(agent.session.log) == 1 and agent.session.log[0]["type"] == EVENT
    assert not agent.session.derive_messages()
    shared = read(hub)
    assert "谨慎记恩" in shared["persona"]
    assert "谨慎记恩" in str(agent.system_prompt.assemble(scope="云含"))
    assert "谨慎记恩" in projection(hub).read_text(encoding="utf-8")
    assert shared["card_state"]["revision"] == 1
    assert commit(hub)["duplicate"]
    assert len(agent.session.log) == 1


def test_saved_card_survives_reload_and_unsaved_card_is_retracted(hub):
    commit(hub, "存档人格")
    hub.loop.flush_all()
    hub.loop.dispose("云含")
    commit(hub, "未保存的未来人格", "card2")
    assert "未来人格" in projection(hub).read_text(encoding="utf-8")
    asyncio.run(hub.handle_request("load_happened", dict(world_id="WORLD01", player_unit_id="WORLD01", player_name="玩家")))
    shared = read(hub)
    assert "存档人格" in shared["persona"] and "未来人格" not in shared["persona"]
    assert shared["card_state"]["revision"] == 1
    assert "未来人格" not in projection(hub).read_text(encoding="utf-8")


def test_unsaved_initial_card_does_not_return_from_text_projection(hub):
    commit(hub)
    path = projection(hub)
    asyncio.run(hub.handle_request("load_happened", dict(world_id="WORLD01", player_unit_id="WORLD01", player_name="玩家")))
    shared = read(hub)
    assert shared["card_state"]["revision"] == 0
    assert "谨慎记恩" not in shared["persona"]
    assert "谨慎记恩" not in path.read_text(encoding="utf-8")


def test_manual_base_persona_is_not_overwritten(hub):
    root = hub.loop.system_prompt._personas_root
    root.mkdir(parents=True)
    manual = root / "云含.txt"
    manual.write_text("人工设定：勇敢但绝不轻许承诺。", encoding="utf-8")
    original = manual.read_bytes()
    commit(hub)
    assert manual.read_bytes() == original
    assert "人工设定：勇敢" in read(hub)["persona"]
    manual.write_text("人工修改：不收弟子。", encoding="utf-8")
    assert "人工修改：不收弟子" in read(hub)["persona"]


def test_projection_manual_edit_is_preserved_and_reported(hub):
    commit(hub)
    path = projection(hub)
    path.write_text("用户编辑的角色卡", encoding="utf-8")
    state = read(hub)["card_state"]
    assert state["projection"]["conflict"]
    with pytest.raises(ValueError, match="人工修改"):
        commit(hub, "另一张卡", "card2")
    assert path.read_text(encoding="utf-8") == "用户编辑的角色卡"
    assert read(hub)["card_state"]["revision"] == 1


def test_stale_revision_and_old_epoch_cannot_overwrite(hub):
    old = read(hub)
    commit(hub)
    with pytest.raises(ValueError, match="修订已经变化"):
        commit(hub, "迟到结果", "card2", state=old["card_state"])
    with pytest.raises(ValueError, match="旧的加载代次"):
        commit(hub, event="card2", memory_epoch=-1)
    assert read(hub)["card_state"]["revision"] == 1


def test_duplicate_event_with_other_content_is_rejected(hub):
    commit(hub)
    with pytest.raises(ValueError, match="其他内容"):
        commit(hub, "不同正文", "card1")


def test_same_name_in_another_world_has_no_automatic_card(hub):
    commit(hub)
    first = projection(hub)
    asyncio.run(hub.handle_request("load_happened", dict(world_id="WORLD02", player_unit_id="WORLD02", player_name="另一玩家")))
    second = rpc(hub, "extension_memory_read", world_id="WORLD02")
    assert "谨慎记恩" not in second["persona"]
    assert second["card_state"]["revision"] == 0
    assert str(first) != str(hub.loop.system_prompt._prompts_root / second["card_state"]["projection"]["path"])


def test_wrong_unit_cannot_modify_same_name_card(hub):
    commit(hub)
    with pytest.raises(ValueError, match="身份冲突"):
        rpc(hub, "extension_persona_commit", unit_id="NPC02", memory_epoch=0,
            expected_etag=read(hub)["card_state"]["etag"], event_id="card2", text="串人", card={})


@pytest.mark.parametrize("change", [dict(event_id="../x"), dict(text=""), dict(text="x"*16001), dict(card=[]), dict(card={"huge":"x"*64001})])
def test_invalid_card_does_not_append(hub, change):
    with pytest.raises(ValueError, match="无效"):
        commit(hub, **change)
    assert not hub.loop.get_any("云含").session.log


def test_project_write_failure_does_not_break_existing_chat(hub, monkeypatch):
    commit(hub)
    path = projection(hub)
    path.with_suffix(".owner.json").write_text("bad json", encoding="utf-8")
    assert "谨慎记恩" in read(hub)["persona"]
    assert read(hub)["card_state"]["projection"]["conflict"]


def test_waiting_for_person_lock_rechecks_load_generation(hub):
    context = read(hub)
    async def scenario():
        lock = hub._lock_for("云含")
        await lock.acquire()
        task = asyncio.create_task(hub.handle_request("extension_persona_commit", dict(
            world_id="WORLD01", npc_name="云含", unit_id="NPC01", memory_epoch=context["memory_epoch"],
            expected_etag=context["card_state"]["etag"], event_id="late", text="迟到卡", card={})))
        await asyncio.sleep(0)
        hub._extension_epoch += 1
        lock.release()
        with pytest.raises(ValueError, match="世界已重载"):
            await task
    asyncio.run(scenario())
    assert not hub.loop.get_any("云含").session.log


def test_payload_is_copied_and_readers_cannot_mutate_card(hub):
    payload = {"core": {"trait": "谨慎"}}
    result = commit(hub, card=payload)
    payload["core"]["trait"] = "被调用方改写"
    result["state"]["card"]["core"]["trait"] = "被读取方改写"
    assert read(hub)["card_state"]["card"]["core"]["trait"] == "谨慎"


def test_only_the_current_persona_contains_its_private_card(hub):
    commit(hub, "仅云含知道的顾虑")
    other = rpc(hub, "extension_memory_read", npc_name="另一人", unit_id="NPC02")
    assert "仅云含知道" not in other["persona"]
    hub.loop.discard_all()
    assert not hub.loop.system_prompt._persona_providers


def test_native_unit_directory_contains_same_card_and_experiences_as_both_prompts(hub):
    commit(hub, card={"game_experiences": ["早年曾在旧山渡修行。"],
                      "adult_profile": {"preferences": "私密偏好只在成人场景使用"}})
    before = read(hub)
    rpc(hub, "extension_memory_append", memory_epoch=before["memory_epoch"], event_id="gift1",
        text="玩家赠予灵草，物品已入袋。")
    hub.loop.flush_all()
    rpc(hub, "extension_memory_append", memory_epoch=before["memory_epoch"], event_id="temporary",
        text="未保存的会面。")
    path = projection(hub)
    assert path.parent.name == "NPC01" and path.parent.parent.name == "WORLD01"
    assert path.name == "人物卡.md"
    assert "私密偏好只在成人场景使用" in path.read_text(encoding="utf-8")
    assert "私密偏好只在成人场景使用" not in read(hub)["persona"]
    rpc(hub, "load_happened", player_unit_id="WORLD01", player_name="玩家")
    state = read(hub)
    for text in (path.read_text(encoding="utf-8"), state["persona"],
                 str(hub.loop.system_prompt.assemble(scope="云含"))):
        assert "旧山渡" in text and "物品已入袋" in text and "未保存的会面" not in text


def test_real_chat_reference_preserves_speaker_and_ignores_internal_text(hub):
    read(hub)
    session = hub.loop.get_any("云含").session
    session.append("turn/start", {"turn": 1, "scene": ""})
    session.append("user/message", {"source": {"kind": "plugin"}, "content": "内部规则"}, {"surfaceOp": "append"})
    user = session.append("user/message", {"content": [{"type": "text", "text": "我答应带来紫灵草。"}]}, {"surfaceOp": "append"})
    reply = session.append("assistant/message", {"reasoning": "私下思量",
            "message": {"content": [{"type": "text", "text": "我等你的消息。"}]}}, {"surfaceOp": "append"})
    session.append("turn/end", {"turn": 1})
    history = read(hub)["chat_history"]
    assert history == [{"turn": 1, "lines": [{"speaker": "玩家", "seq": user["seq"], "text": "我答应带来紫灵草。"},
                                            {"speaker": "NPC", "seq": reply["seq"], "text": "我等你的消息。"}]}]


def test_reading_prior_hash_projection_keeps_its_contents(hub):
    import hashlib
    import json
    commit(hub)
    digest = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
    root = hub.loop.system_prompt._personas_root
    old = root / "_real_world" / digest("WORLD01") / (digest("NPC01") + ".txt")
    old.parent.mkdir(parents=True)
    prior_text = "0.22.8 已托管的角色卡文本"
    old.write_text(prior_text, encoding="utf-8")
    old.with_suffix(".owner.json").write_text(json.dumps({
        "world_id": "WORLD01", "unit_id": "NPC01", "hashes": [digest(prior_text)]}), encoding="utf-8")
    assert read(hub)["card_state"]["projection"]["path"].endswith("/WORLD01/NPC01/人物卡.md")
    assert old.read_text(encoding="utf-8") == prior_text
    old.write_text("人工保留的旧版文本", encoding="utf-8")
    assert read(hub)["card_state"]["projection"]["conflict"]
    assert old.read_text(encoding="utf-8") == "人工保留的旧版文本"
