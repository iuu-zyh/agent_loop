"""共享真实 Session，验证存档、冻结、身份和重复结果边界。"""
import asyncio
from pathlib import Path

import pytest

from agent_loop.agent_loop import AgentLoop
from agent_loop.agent.system_prompt import SystemPrompt
from agent_loop.llm.stub_client import StubLlmClient
from agent_loop.transport.bridge import StubGameBridge
from agent_loop.transport.ws_channel import ChatHub, WsServer


@pytest.fixture
def hub(tmp_path):
    loop = AgentLoop.reset_for_test(storage_root=str(tmp_path / "sessions"),
                                   bridge=StubGameBridge(), llm=StubLlmClient())
    loop.set_world("PLAYER01", "玩家", "PLAYER01")
    SystemPrompt.reset_for_test()
    prompt = SystemPrompt(prompts_root=tmp_path / "prompts")
    loop.system_prompt = prompt
    return ChatHub(loop, WsServer(port=0))


def params(**changes):
    return dict(world_id="PLAYER01", npc_name="云含", unit_id="NPC01", **changes)


def run(hub, method, p=None):
    return asyncio.run(hub.handle_request(method, params() if p is None else p))


def append(hub, event="event1", text="玩家讨要灵草，我拒绝了。", epoch=None):
    return run(hub, "extension_memory_append", params(
        event_id=event, text=text,
        memory_epoch=hub._extension_epoch if epoch is None else epoch))


def test_reads_shared_persona_and_appends_once_without_chat_turn(hub, tmp_path):
    folder = tmp_path / "prompts" / "personas"
    folder.mkdir(parents=True)
    (folder / "云含.txt").write_text("谨慎，记恩，重视修炼。", encoding="utf-8")
    first = run(hub, "extension_memory_read")
    assert first["persona"].startswith("谨慎，记恩，重视修炼。")
    assert first["unit_id"] == "NPC01"
    assert append(hub) == {"recorded": True, "duplicate": False}
    assert append(hub) == {"recorded": True, "duplicate": True}
    agent = hub.loop.get_any("云含")
    assert len(agent.session.log) == 1
    assert agent.session.log[0]["type"] == "user/message"
    assert agent.session.log[0]["data"]["source"]["plugin"] == "MOD_bsV3s2"
    assert "拒绝" in run(hub, "extension_memory_read")["recent_memory"]


def test_monthly_reservations_do_not_displace_completed_interactions(hub):
    for month in range(2, 6):
        append(hub, f"monthly.result.{month}", f"第{month}月已完成的互动")
    for month in range(2, 6):
        append(hub, f"monthly.intent.{month}", "开始考虑本月行动")
    append(hub, "monthly.claim.6", "旧版本行动占位")
    append(hub, "new-interaction", "本月刚完成的互动")

    recent = run(hub, "extension_memory_read")["recent_memory"]
    assert "本月刚完成的互动" in recent
    assert all(f"第{month}月已完成的互动" in recent for month in range(2, 6))
    assert "开始考虑本月行动" not in recent
    assert "旧版本行动占位" not in recent
    assert append(hub, "monthly.intent.2")["duplicate"]


def test_prompt_panel_previews_current_shared_card_without_editing_it(hub, tmp_path):
    folder = tmp_path / "prompts" / "personas"
    folder.mkdir(parents=True)
    manual = folder / "云含.txt"
    manual.write_text("手写人设", encoding="utf-8")
    read = run(hub, "extension_memory_read", params(persona_preview=True))
    assert read["persona_preview"].startswith("手写人设")
    assert read["persona_available"] is False
    assert read["card_state"]["revision"] == 0
    assert hub.loop.get_any("云含") is None
    assert "云含" not in hub.loop.identity.units
    assert not (folder / "_real_world").exists()
    writable = run(hub, "extension_memory_read")
    assert "persona_preview" not in writable
    run(hub, "extension_persona_commit", params(
        event_id="card1", memory_epoch=writable["memory_epoch"],
        expected_etag=writable["card_state"]["etag"], text="已生成人物设定",
        card={"user_locked": True, "game_experiences": ["曾在云山修行"]}))
    hub.loop.flush_all()
    append(hub, "new-note", "还没存档的交互结果")
    read = run(hub, "extension_memory_read", params(persona_preview=True))
    assert read["persona_available"] is True
    path = tmp_path / "prompts" / read["card_state"]["projection"]["path"]
    assert read["persona_preview"] == path.read_text(encoding="utf-8")
    assert read["card_state"]["card"]["user_locked"] is True
    assert "还没存档的交互结果" in read["persona_preview"]
    run(hub, "load_happened", {"world_id": "PLAYER01", "player_unit_id": "PLAYER01", "player_name": "玩家"})
    restored = run(hub, "extension_memory_read", params(persona_preview=True))["persona_preview"]
    assert "已生成人物设定" in restored and "曾在云山修行" in restored
    assert "还没存档的交互结果" not in restored
    assert manual.read_text(encoding="utf-8") == "手写人设"


def test_standalone_chat_does_not_convert_its_summary_to_shared_persona(hub, tmp_path, monkeypatch):
    from agent_loop.session import extension_persona

    summary = "这是八荒智能体自己的聊天纪要。"
    monkeypatch.setattr(extension_persona, "latest_summary", lambda _: {"text": summary})
    agent = hub.loop.create("云含")
    agent.set_unit_id("NPC01")
    prompt = agent.system_prompt.assemble(scope=agent.id)
    assert "共享人物卡" not in str(prompt)
    assert summary not in str(prompt)
    assert not (tmp_path / "prompts/personas/_real_world").exists()
    preview = run(hub, "extension_memory_read", params(persona_preview=True))
    assert preview["persona_available"] is False
    assert summary not in preview["persona_preview"]
    append(hub, "actual-note", "此前扩展记录的真实经历")
    preview = run(hub, "extension_memory_read", params(persona_preview=True))
    assert preview["persona_available"] is True
    assert "此前扩展记录的真实经历" in preview["persona_preview"]
    assert summary in preview["persona_preview"]


def test_frozen_live_memory_is_used_and_unsaved_increment_is_discarded(hub):
    append(hub, "saved", "已存档的经历")
    hub.loop.flush_all()
    hub.loop.dispose("云含")
    frozen = hub.loop.get_any("云含")
    append(hub, "unsaved", "未存档的经历")
    assert hub.loop.get_any("云含") is frozen
    run(hub, "load_happened", {"world_id": "PLAYER01", "player_unit_id": "PLAYER01", "player_name": "玩家"})
    read = run(hub, "extension_memory_read")
    assert "已存档" in read["recent_memory"]
    assert "未存档" not in read["recent_memory"]
    assert append(hub, "saved")["duplicate"]


def test_same_world_reload_rejects_old_memory_context(hub):
    epoch = run(hub, "extension_memory_read")["memory_epoch"]
    run(hub, "load_happened", {"world_id": "PLAYER01", "player_unit_id": "PLAYER01", "player_name": "玩家"})
    with pytest.raises(ValueError, match="旧的加载代次"):
        append(hub, epoch=epoch)
    assert not hub.loop.get_any("云含")


@pytest.mark.parametrize("change", [dict(world_id="OTHER"), dict(unit_id=""),
                                     dict(npc_name="../别的角色"), dict(npc_name="")])
def test_inaccurate_identity_is_rejected(hub, change):
    p = params()
    p.update(change)
    with pytest.raises(ValueError):
        run(hub, "extension_memory_read", p)
    assert not hub.loop.store


def test_name_collision_cannot_mix_memory(hub):
    append(hub)
    p = params()
    p["unit_id"] = "NPC02"
    with pytest.raises(ValueError, match="身份冲突"):
        run(hub, "extension_memory_read", p)
    assert hub.loop.get_any("云含").unit_id == "NPC01"


def test_unidentified_old_session_cannot_be_assigned_to_new_person(hub):
    agent = hub.loop.create("云含")
    agent.session.append("user/message", {"role": "user", "content": "旧经历"})
    with pytest.raises(ValueError, match="无法确认"):
        run(hub, "extension_memory_read")
    assert not agent.unit_id


def test_waiting_lock_rechecks_reload_before_writing(hub):
    async def scenario():
        lock = hub._lock_for("云含")
        await lock.acquire()
        task = asyncio.create_task(hub.handle_request("extension_memory_append", params(
            event_id="late", text="旧世界结果", memory_epoch=hub._extension_epoch)))
        await asyncio.sleep(0)
        hub._extension_epoch += 1
        lock.release()
        with pytest.raises(ValueError, match="世界已重载"):
            await task
    asyncio.run(scenario())
    assert not hub.loop.get_any("云含")


@pytest.mark.parametrize("event,text", [("bad/id", "经历"), ("", "经历"),
                                        ("valid", ""), ("valid", "x" * 8001)])
def test_invalid_memory_event_is_rejected(hub, event, text):
    with pytest.raises(ValueError, match="事件编号或内容"):
        append(hub, event, text)
    assert not hub.loop.get_any("云含").session.log


def test_host_lifecycle_and_memory_route_contract():
    root = Path(__file__).resolve().parents[1]
    mod = (root / "csharp/app/ModMain.cs").read_text(encoding="utf-8-sig")
    bridge = (root / "csharp/app/ExtensionHost.cs").read_text(encoding="utf-8-sig")
    assert "ExtensionHost.Attach(_wsClient, _dispatcher)" in mod
    assert mod.index("ExtensionHost.Detach()") < mod.index("_wsClient.Stop()")
    assert "ExtensionHost.Invalidate();" in mod
    assert 'Request("extension_memory_read"' in bridge
    assert 'Request("extension_memory_append"' in bridge
    assert 'npcUnitId: unitId' in bridge
