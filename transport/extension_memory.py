"""扩展共用当前人物会话，保存与读档继续由 AgentLoop 管理。"""
import re

from ..session.history import project_ui_history


def _identity(hub, params):
    world = str(params.get("world_id") or "")
    name = str(params.get("npc_name") or "").strip()
    unit_id = str(params.get("unit_id") or "").strip()
    if not world or world != str(hub.loop.player_unit_id or "") or not hub.loop.world_id:
        raise ValueError("扩展请求的存档身份无效")
    if not name or any(c in name for c in "/\\\0") or not unit_id:
        raise ValueError("扩展请求缺少准确人物身份")
    return name, unit_id


def _agent(hub, name, unit_id, *, create=True):
    known = hub.loop.identity.units.get(name)
    if known and known != unit_id:
        raise ValueError("同名人物身份冲突，拒绝混用记忆")
    agent = hub.loop.get_any(name) or hub.loop.resume_if_on_disk(name)
    if agent is not None:
        actual = str(getattr(agent, "unit_id", "") or "")
        if actual and actual != unit_id:
            raise ValueError("当前人物会话属于另一单位")
        if not actual and not known and agent.session.log:
            raise ValueError("旧会话无法确认原始人物身份")
    elif create:
        agent = hub.loop.create(name)
    if not create:
        return agent
    agent.set_unit_id(unit_id)
    hub.loop.identity.remember(name, unit_id)
    return agent


def _chat_history(session):
    items = project_ui_history(session, max_turns=32, scene="")["items"]
    turns = {}
    for item in items:
        kind = item["kind"]
        if kind not in {"user", "assistant"}:
            continue
        turn = turns.setdefault(item["turn"], {"turn": item["turn"], "lines": []})
        lines = turn["lines"]
        if len(lines) < 6:
            lines.append({"speaker": "玩家" if kind == "user" else "NPC",
                          "seq": item["seq"], "text": item["text"][:360]})
    return [turn for turn in turns.values() if any(line["speaker"] == "玩家" for line in turn["lines"])
            and any(line["speaker"] == "NPC" for line in turn["lines"])]


async def handle(hub, method, params):
    name, unit_id = _identity(hub, params)
    epoch = getattr(hub, "_extension_epoch", 0)
    if method in {"extension_memory_append", "extension_persona_commit"} and params.get("memory_epoch") != epoch:
        raise ValueError("扩展记忆来自旧的加载代次")
    async with hub._lock_for(name):
        # 等待人物回合锁期间可能已经读档，必须在真正读取或追加前再次核对。
        _identity(hub, params)
        if epoch != getattr(hub, "_extension_epoch", 0):
            raise ValueError("等待期间世界已重载")
        from ..session import extension_persona
        world = str(hub.loop.player_unit_id)
        preview = method == "extension_memory_read" and params.get("persona_preview") is True
        agent = _agent(hub, name, unit_id, create=not preview)
        if preview:
            state = (extension_persona.snapshot(agent, world, agent.system_prompt._personas_root, unit_id=unit_id)
                     if agent is not None else {"revision": 0})
            available = bool(state["revision"] or state.get("experiences"))
            text = (extension_persona.render(agent, world, state) if available
                    else hub.loop.system_prompt._load_base_persona(name))
            return {"unit_id": unit_id, "memory_epoch": epoch, "card_state": state,
                    "persona_available": available, "persona_preview": text}
        if method == "extension_persona_commit":
            return extension_persona.commit(agent, world, agent.system_prompt._personas_root, params)
        if method == "extension_memory_read":
            card = extension_persona.snapshot(agent, world, agent.system_prompt._personas_root)
            return {"npc_name": name, "unit_id": unit_id, "memory_epoch": epoch,
                    "persona": agent.system_prompt._load_persona(name, shared=extension_persona.as_prompt(card)),
                    "base_persona": agent.system_prompt._load_base_persona(name),
                    "card_state": card, "recent_memory": card["experiences"],
                    "chat_history": _chat_history(agent.session)}
        event_id = str(params.get("event_id") or "")
        text = str(params.get("text") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", event_id) or not text or len(text) > 8000:
            raise ValueError("扩展记忆的事件编号或内容无效")
        note_id = "extension:MOD_bsV3s2:" + event_id
        if any(e.get("data", {}).get("id") == note_id for e in agent.session.log):
            return {"recorded": True, "duplicate": True}
        agent.session.append("user/message", {
            "role": "user", "content": [{"type": "text", "text": text}], "id": note_id,
            "source": {"kind": "plugin", "plugin": "MOD_bsV3s2", "unit_id": unit_id},
        }, {"surfaceOp": "append"})
        # 同一人物的文本视图跟随原有会话，不另写一份无法回档的经历账本。
        extension_persona.snapshot(agent, world, agent.system_prompt._personas_root)
        return {"recorded": True, "duplicate": False}
