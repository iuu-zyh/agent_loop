import asyncio

import pytest

from agent_loop.transport.bridge import RoutingGameBridge, WsGameBridge
from test_extension_tools import agent, definition
from agent_loop.tools import extensions


@pytest.fixture(autouse=True)
def reset_extensions():
    extensions.clear()
    yield
    extensions.clear()


def test_dynamic_tool_executes_through_production_routing_bridge(tmp_path):
    entry = definition()
    extensions.replace_snapshot([entry])
    requests = []

    class Ws:
        async def request(self, method, params, **kwargs):
            requests.append((method, params))
            return {"success": True, "data": {"observed": True}}

    obj = agent(tmp_path)
    obj.bridge = RoutingGameBridge(WsGameBridge(Ws()))
    asyncio.run(obj._execute_tool_calls([
        {"id": "routed-call", "name": "ext_MOD_bsV3s2_observe", "arguments": {"limit": 1}}
    ], 1, 1))

    assert requests == [("call_extension_tool", {
        "name": "ext_MOD_bsV3s2_observe", "registration": "registration1",
        "call_id": "routed-call", "arguments": {"limit": 1},
        "npc_id": "林婉清", "unit_id": "NPC01",
    })]
    result = next(e for e in obj.session.log if e["type"] == "tool/result")
    assert "observed" in str(result["data"])


def test_routed_dynamic_tool_cancellation_preserves_registration():
    async def run():
        started = asyncio.Event()
        requests = []

        class Ws:
            async def request(self, method, params, **kwargs):
                requests.append((method, params))
                if method == "call_extension_tool":
                    started.set()
                    await asyncio.Future()
                return {"success": True}

        bridge = RoutingGameBridge(WsGameBridge(Ws()))
        task = asyncio.create_task(bridge.call_extension_tool(
            definition(), {"limit": 1}, npc_id="林婉清", unit_id="NPC01", call_id="cancel-call"))
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert requests[-1] == ("extension_tool_cancel", {
            "registration": "registration1", "call_id": "cancel-call", "unit_id": "NPC01"})

    asyncio.run(run())


@pytest.mark.parametrize("read_only,registered,want", [
    (True, True, "pass"),
    (False, True, "block"),
    (True, False, "block"),
])
def test_room_allows_only_registered_readonly_dynamic_tools(read_only, registered, want):
    from agent_loop.room.room_flow import judge_proposal

    if registered:
        extensions.replace_snapshot([definition(read_only=read_only)])
    result = judge_proposal("ext_MOD_bsV3s2_observe", {"limit": 1}, caller="A",
                            members=["A", "B"], proposals={}, room_id="room")
    assert result[0] == want

# 预制体与 C# 的接线契约，实际渲染另由游戏内验收。
def test_shared_card_uses_prefab_and_exact_chat_identity():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    ui = root / "csharp" / "UI"
    chat = (ui / "AbChatPanel.cs").read_text(encoding="utf-8")
    opener = (ui / "ConfigPanelOpener.cs").read_text(encoding="utf-8")
    panel = (ui / "AbConfigPanel.cs").read_text(encoding="utf-8")
    presenter = (ui / "ConfigPresenter.cs").read_text(encoding="utf-8")
    prefab = (root / "unity-overlay/Assets/Resources/UI/UIConfigAi.prefab").read_text(encoding="utf-8")
    for node in ("NewNpcBtn", "PromptInput", "SavePromptBtn", "DeletePromptBtn", "ResetPromptBtn"):
        assert "BG/PagePrompt/" + node in panel
        assert "m_Name: " + node in prefab
    assert "unit != null && !guessed" in chat
    assert "_window.IsRoomMode ? null : _personaUnitId, allowNpcPanel: false" in chat
    assert "HandleToggle(n, unitId, allowNpcPanel)" in opener
    assert panel.count("ShowPanel(n, unitId, allowNpcPanel)") == 2
    assert "allowNpcPanel && _currentNpcId.Length == 0" in presenter


def test_shared_card_selection_is_read_only_and_scoped():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "csharp/UI/ConfigPresenter.cs").read_text(encoding="utf-8")
    select = source.split("private void SelectFile(", 1)[1].split("bool virtualItem", 1)[0]
    assert select.index("SetActive(selected, true)") < select.index("if (path == SharedCardPath)")
    assert "RefreshSharedPersona(_promptView, ExtensionHost.Generation, _personaUnitId)" in select
    assert "PromptInput.readOnly = preview" in source
    for button in ("save", "delete", "reset"):
        assert button + ".interactable = !preview" in source
    assert "generation == ExtensionHost.Generation && unitId == _personaUnitId" in source
    assert "_currentPath == SharedCardPath && view == _promptView" in source
