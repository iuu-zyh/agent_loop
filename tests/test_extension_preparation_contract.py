"""原聊天接线检查：扩展只准备资料，不接走聊天引擎或提前登记正式回合。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_original_send_and_turn_start_wait_inside_preparation_continuation():
    source = (ROOT / "csharp/UI/ChatPresenter.cs").read_text(encoding="utf-8-sig")
    submitted = source[source.index("private void OnSubmitRequested()"):]
    gate = submitted.index("SendPreparedSolo(npc, () => {")
    begin = submitted.index('TurnRegistry.Begin(npc, "玩家发消息")')
    send = submitted.index("_ws.SendPlayerMessage(npc, clean")
    assert gate < begin < send
    assert "await ExtensionHost.PrepareNpcChat(unitId, pending.Token)" in source
    assert "generation != ExtensionHost.Generation" in source
    assert "UnitIdRegistry.IdOf(npc) != unitId" in source


def test_window_close_and_disposal_cancel_unsent_preparation():
    source = (ROOT / "csharp/UI/ChatPresenter.cs").read_text(encoding="utf-8-sig")
    close = source[source.index("private void OnCloseClicked()"):]
    assert close.index("CancelCardPreparation(") < close.index("DisposeAgentOnServer(")
    destroy = source[source.index("private void OnDestroy()"):]
    assert "foreach (var npc in new List<string>(_cardPreparations.Keys)) CancelCardPreparation(npc)" in destroy
    assert 'TurnRegistry.IsRunning(npc) || _cardPreparations.ContainsKey(npc)' in source
    assert "TurnRegistry.End(" not in source


def test_standalone_prompt_page_loads_regular_files_before_optional_card():
    source = (ROOT / "csharp/UI/ConfigPresenter.cs").read_text(encoding="utf-8-sig")
    block = source[source.index("private void RequestPrompts()"):source.index("private void RebuildFileList(")]
    assert block.index("RebuildFileList(_lastGroups)") < block.index("_ = AddExistingPersonaRow(")
    assert "if (hasNpc && canGenerate) InsertSharedPersonaRow(canGenerate)" in block
    assert 'response["data"]?["memory"]?["persona_available"]?.Value<bool>() != true' in block
    chat = (ROOT / "csharp/UI/ChatPresenter.cs").read_text(encoding="utf-8-sig")
    send = chat[chat.index("private async void SendPreparedSolo("):]
    assert send.index("if (!ExtensionHost.HasChatPreparation") < send.index("send();") < send.index("await ExtensionHost.PrepareNpcChat")
