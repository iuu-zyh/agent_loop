import asyncio
from pathlib import Path

import pytest

from agent_loop.tools import extensions
from agent_loop.agent.system_prompt import SystemPrompt
from agent_loop.agent.dialogue_agent import DialogueAgent
from agent_loop.session.session import Session
from agent_loop.transport.bridge import WsGameBridge
from agent_loop.transport.ws_channel import ChatHub, WsServer


def definition(read_only=True, token="registration1"):
    return {"owner": "MOD_bsV3s2", "registration": token, "read_only": read_only,
            "timeout_ms": 30000, "schema": {"type": "function", "function": {
                "name": "ext_MOD_bsV3s2_observe", "description": "查询当前人物的扩展资料",
                "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}},
                               "required": ["limit"], "additionalProperties": False}}}}


@pytest.fixture(autouse=True)
def clean_registry():
    extensions.clear()
    yield
    extensions.clear()


def test_snapshot_is_atomic_and_copy_isolated(tmp_path):
    entry = definition()
    extensions.replace_snapshot([entry])
    entry["schema"]["function"]["description"] = "changed"
    assert extensions.get(entry["schema"]["function"]["name"])["schema"]["function"]["description"] != "changed"
    with pytest.raises(ValueError):
        extensions.replace_snapshot([entry, entry])
    assert len(extensions.snapshot()) == 1


@pytest.mark.parametrize("mutate", [
    lambda e: e.update(owner="bad-owner"),
    lambda e: e.update(read_only="true"),
    lambda e: e.update(timeout_ms=True),
    lambda e: e["schema"]["function"].update(name="inspect_unit"),
    lambda e: e["schema"]["function"].update(name="ext_other_query"),
    lambda e: e["schema"]["function"]["parameters"].update(required=["missing"]),
    lambda e: e["schema"]["function"]["parameters"].update(oneOf=[]),
    lambda e: e["schema"]["function"]["parameters"]["properties"].update(initiator_id={"type": "string"}),
])
def test_invalid_definitions_are_rejected(mutate):
    entry = definition()
    mutate(entry)
    with pytest.raises(ValueError):
        extensions.replace_snapshot([entry])
    assert not extensions.snapshot()


def test_real_prompt_assembly_tracks_registration_and_unload(tmp_path):
    prompt = SystemPrompt(prompts_root=tmp_path)
    original = prompt.assemble()["tools"]
    extensions.replace_snapshot([definition()])
    assembly = prompt.assemble()
    assert len(assembly["tools"]) == len(original) + 1
    assert assembly["tools"][-1]["function"]["name"] == "ext_MOD_bsV3s2_observe"
    extensions.replace_snapshot([])
    assert prompt.assemble()["tools"] == original
    assert assembly["extension_tools"], "请求必须保留当时的注册版本"


@pytest.mark.parametrize("args", [{}, {"limit": True}, {"limit": "1"}, {"limit": 1, "initiator_id": "other"}])
def test_argument_validation(args):
    assert extensions.argument_error(definition(), args)


def agent(tmp_path):
    obj = DialogueAgent(session=Session(id="林婉清", header={"id": "林婉清"}),
                        system_prompt=SystemPrompt(prompts_root=tmp_path))
    obj.set_unit_id("NPC01")
    return obj


def test_dialogue_uses_extension_route_and_trusted_actor(tmp_path):
    entry = definition()
    extensions.replace_snapshot([entry])
    obj = agent(tmp_path)
    seen = []

    class Bridge:
        def call_extension_tool(self, entry, args, **kwargs):
            seen.append((entry, args, kwargs))
            return {"success": True, "data": {"observed": True}}

    obj.bridge = Bridge()
    asyncio.run(obj._execute_tool_calls([{"id": "call1", "name": entry["schema"]["function"]["name"],
                                         "arguments": {"limit": 1}}], 1, 1))
    assert seen[0][1] == {"limit": 1}
    assert seen[0][2] == {"npc_id": "林婉清", "unit_id": "NPC01", "call_id": "call1"}
    assert any(e["type"] == "tool/result" for e in obj.session.log)


@pytest.mark.parametrize("scenario", ["busy", "no_tools", "invalid", "replaced", "unloaded"])
def test_dialogue_blocks_without_invoking_handler(tmp_path, scenario):
    entry = definition(read_only=False)
    extensions.replace_snapshot([entry])
    frozen = extensions.snapshot()
    obj = agent(tmp_path)
    invoked = []

    class Bridge:
        def call_extension_tool(self, *args, **kwargs):
            invoked.append(True)
            return {"success": True, "data": {}}

    obj.bridge = Bridge()
    obj.speech_only_turn = scenario == "busy"
    obj.no_tools_turn = scenario == "no_tools"
    if scenario == "replaced":
        extensions.replace_snapshot([definition(token="new")])
    if scenario == "unloaded":
        extensions.clear()
    args = {"limit": "invalid" if scenario == "invalid" else 1}
    asyncio.run(obj._execute_tool_calls([{"id": "call1", "name": entry["schema"]["function"]["name"],
                                         "arguments": args}], 1, 1, frozen))
    assert any(e["type"] == "tool/result" for e in obj.session.log)
    assert not invoked, "拦截后不得进入执行器"


def test_sync_rpc_and_disconnect_cleanup():
    async def run():
        hub = ChatHub.__new__(ChatHub)
        result = await hub.handle_request("extension_tools_sync", {"protocol": 1, "tools": [definition()]})
        assert result == {"protocol": 1, "tools": 1}
        with pytest.raises(ValueError):
            await hub.handle_request("extension_tools_sync", {"protocol": 2, "tools": []})
        WsServer()._drop_pending_on_disconnect()
        assert not extensions.snapshot()
    asyncio.run(run())


def test_bridge_cancellation_routes_cancel_to_same_registration():
    async def run():
        started = asyncio.Event()
        calls = []

        class Ws:
            async def request(self, method, params, **kwargs):
                calls.append((method, params))
                if method == "call_extension_tool":
                    started.set()
                    await asyncio.Future()
                return {"success": True}

        task = asyncio.create_task(WsGameBridge(Ws()).call_extension_tool(definition(), {"limit": 1},
                                                                         unit_id="NPC01", call_id="c1"))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert calls[-1] == ("extension_tool_cancel", {"registration": "registration1", "call_id": "c1", "unit_id": "NPC01"})
    asyncio.run(run())


def test_main_thread_and_lifecycle_wiring_contract():
    root = Path(__file__).resolve().parents[1]
    mod = (root / "csharp/app/ModMain.cs").read_text(encoding="utf-8")
    ws = (root / "csharp/bridge/WsClient.cs").read_text(encoding="utf-8")
    assert "ExtensionTools.Attach(_wsClient, _dispatcher)" in mod
    assert mod.index("ExtensionTools.Detach()") < mod.index("_wsClient.Stop()")
    assert "_dispatcher.Enqueue(() => ExtensionTools.Execute(method, p, _dispatcher))" in ws
    assert "_ = HandleExtensionRequest(ws, reqId, method, p)" in ws
    assert "(Task<JObject>)await job" in ws


def test_readonly_extension_remains_available_while_busy(tmp_path):
    entry = definition(read_only=True)
    extensions.replace_snapshot([entry])
    obj = agent(tmp_path)
    obj.speech_only_turn = True
    seen = []

    class Bridge:
        def call_extension_tool(self, *args, **kwargs):
            seen.append(kwargs)
            return {"success": True, "data": {}}

    obj.bridge = Bridge()
    asyncio.run(obj._execute_tool_calls([{"id": "c1", "name": entry["schema"]["function"]["name"],
                                         "arguments": {"limit": 1}}], 1, 1))
    assert len(seen) == 1


def test_real_websocket_extension_protocol_roundtrip():
    import json
    import websockets

    async def run():
        ws = WsServer(port=0)
        hub = ChatHub.__new__(ChatHub)
        ws.register_request_handler(hub.handle_request)
        await ws.start()
        try:
            async with websockets.connect(f"ws://127.0.0.1:{ws.bound_port}") as client:
                await client.send(json.dumps({"type": "request", "req_id": "register",
                    "method": "extension_tools_sync", "params": {"protocol": 1, "tools": [definition()]}}))
                registered = json.loads(await asyncio.wait_for(client.recv(), 3))
                assert registered["ok"] and registered["data"]["tools"] == 1
                call = asyncio.create_task(WsGameBridge(ws).call_extension_tool(definition(), {"limit": 1},
                                                                                 unit_id="NPC01", call_id="c1"))
                request = json.loads(await asyncio.wait_for(client.recv(), 3))
                assert request["method"] == "call_extension_tool"
                assert request["params"]["unit_id"] == "NPC01"
                await client.send(json.dumps({"type": "response", "req_id": request["req_id"],
                    "ok": True, "data": {"result": "observed"}}))
                assert await call == {"success": True, "data": {"result": "observed"}}
                await client.send(json.dumps({"type": "request", "req_id": "unregister",
                    "method": "extension_tools_sync", "params": {"protocol": 1, "tools": []}}))
                response = json.loads(await asyncio.wait_for(client.recv(), 3))
                assert response["ok"] and not extensions.snapshot()
        finally:
            await ws.stop()
    asyncio.run(run())
