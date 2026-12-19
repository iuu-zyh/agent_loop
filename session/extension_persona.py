"""共享角色卡只存取修订与文本投影，内容和生成策略由扩展提供。"""
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path, PureWindowsPath

from ..compaction.summary import latest as latest_summary
from .session import derive_event_message

EVENT = "extension/persona"
PLUGIN = "MOD_bsV3s2"


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def current(agent, world, *, unit_id=None):
    unit_id = str(unit_id or agent.unit_id or "")
    for event in reversed(agent.session.log):
        data = event.get("data") or {}
        if (event.get("type") == EVENT and data.get("plugin") == PLUGIN
                and data.get("world_id") == world and data.get("unit_id") == unit_id):
            return json.loads(_encoded(data))
    return {"revision": 0, "etag": _digest(_encoded([world, unit_id, None])),
            "text": "", "card": {}, "world_id": world, "unit_id": unit_id}


def _atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".card-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _check_path(path, root):
    for parent in [path, *path.parents]:
        try:
            info = parent.lstat()
        except FileNotFoundError:
            info = None
        if info is not None:
            attributes = getattr(info, "st_file_attributes", 0)
            if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("自动角色卡路径包含链接")
        if parent == root:
            break


def _path_component(value):
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) and not PureWindowsPath(value).is_reserved():
        return value
    return "id-" + _digest(value)


def _owned(path, root):
    owner = path.with_suffix(".owner.json")
    _check_path(path, root)
    _check_path(owner, root)
    value = json.loads(owner.read_text(encoding="utf-8")) if owner.exists() else {}
    if not isinstance(value, dict):
        raise ValueError("角色卡投影归属记录无效")
    return value


def _belongs_to(owner, world, unit_id):
    return owner.get("world_id") == world and owner.get("unit_id") == unit_id


def _text(message):
    content = message.get("content")
    if isinstance(content, str):
        return content
    return "\n".join(str(b.get("text") or "") for b in content or []
                     if isinstance(b, dict) and b.get("type") == "text")


def _shared_experiences(agent, card):
    records = []
    budget = 3400
    for seq in reversed(agent.session.surface.nodes[-160:]):
        message = derive_event_message(agent.session.log[seq]) or {}
        source = message.get("source") or {}
        if source.get("kind") != "plugin" or source.get("plugin") != PLUGIN or source.get("unit_id") != card["unit_id"]:
            continue
        text = _text(message).strip()
        note_id = str(message.get("id") or "")
        if not text or note_id.startswith((
            f"extension:{PLUGIN}:monthly.claim.",
            f"extension:{PLUGIN}:monthly.intent.",
        )):
            continue
        line = f"- 会话事件 {seq} · {text[:480]}"
        records.append(line)
        budget -= len(line)
        if len(records) >= 8 or budget < 500:
            break
    # 智能体自己的压缩纪要已有独立入口，不能凭它把普通会话变成共享人物卡。
    if not card["revision"] and not records:
        return ""
    game_notes = card.get("card", {}).get("game_experiences")
    sections = []
    if isinstance(game_notes, list):
        notes = ["- " + row[:350] for row in game_notes[:6] if isinstance(row, str) and row.strip()]
        if notes:
            sections.append("【原生经历】\n" + "\n".join(notes))
    summary = latest_summary(agent.session)
    if summary and summary.get("text"):
        sections.append("【会话长期摘要，仅供回忆】\n" + str(summary["text"])[-1800:])
    if records:
        sections.append("【共享交互记事】\n" + "\n".join(reversed(records)))
    return "\n\n".join(sections)


def render(agent, world, card):
    base = agent.system_prompt._load_base_persona(agent.id)
    text = (f"# {agent.id}\n\n存档编号 {world} · NPC 编号 {card['unit_id']} · 设定修订 {card['revision']}\n\n"
            f"## 基础人设\n\n{base}\n\n## 自动设定\n\n{card['text']}\n\n"
            f"## 角色经历与记忆\n\n{card['experiences']}\n")
    adult = card.get("card", {}).get("adult_profile")
    if isinstance(adult, dict):
        text += "\n## NSFW 私密资料\n\n" + "\n".join(str(v) for v in adult.values() if isinstance(v, str) and v.strip()) + "\n"
    return text


def _projection(agent, world, personas_root, card):
    root = Path(personas_root)
    if not root.is_absolute():
        root = root.absolute()
    unit_id = card["unit_id"]
    location = root / "_real_world"
    legacy = location / _digest(world) / (_digest(unit_id) + ".txt")
    legacy_owner = _owned(legacy, root)
    if legacy.exists() and (not _belongs_to(legacy_owner, world, unit_id)
                            or _digest(legacy.read_text(encoding="utf-8-sig")) not in legacy_owner.get("hashes", [])):
        return {"path": legacy.relative_to(root.parent).as_posix(), "conflict": True}
    path = location / _path_component(world) / _path_component(unit_id) / "人物卡.md"
    owned = _owned(path, root)
    if owned and not _belongs_to(owned, world, unit_id):
        # Windows 大小写碰撞时保住先有目录，同时为另一身份保留独立位置。
        path = location / ("id-" + _digest(world)) / ("id-" + _digest(unit_id)) / "人物卡.md"
        owned = _owned(path, root)
    relative = path.relative_to(root.parent).as_posix()
    if not card["text"] and not card["experiences"] and not path.exists():
        return {"path": relative, "conflict": False}
    text = render(agent, world, card)
    old_hash = _digest(path.read_text(encoding="utf-8-sig")) if path.exists() else None
    known = owned.get("hashes", []) if _belongs_to(owned, world, unit_id) else []
    if old_hash is not None and old_hash not in known:
        return {"path": relative, "conflict": True}
    new_hash = _digest(text)
    if old_hash != new_hash:
        # 意图先落盘，崩溃在两次写之间时，旧文件和新文件都能被识别为本扩展投影。
        hashes = list(dict.fromkeys([new_hash, old_hash, *known]))[:8]
        _atomic(path.with_suffix(".owner.json"), _encoded({"world_id": world, "unit_id": unit_id, "hashes": hashes}))
        _atomic(path, text)
    return {"path": relative, "conflict": False}


def snapshot(agent, world, personas_root, *, unit_id=None):
    card = current(agent, world, unit_id=unit_id)
    card["experiences"] = _shared_experiences(agent, card)
    try:
        card["projection"] = _projection(agent, world, personas_root, card)
    except (OSError, ValueError) as error:
        card["projection"] = {"conflict": True, "error": str(error)}
    return card


def prompt_text(agent, world, personas_root):
    return as_prompt(snapshot(agent, world, personas_root))


def as_prompt(card):
    return "\n\n".join(part for part in (card["text"], card["experiences"]) if part)


def commit(agent, world, personas_root, params):
    event_id = str(params.get("event_id") or "")
    text = params.get("text")
    payload = params.get("card")
    if (not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", event_id)
            or not isinstance(text, str) or not text.strip() or len(text) > 16000
            or not isinstance(payload, dict) or len(_encoded(payload)) > 64000):
        raise ValueError("角色卡编号、正文或结构无效")
    signature = _digest(_encoded([text, payload]))
    for event in reversed(agent.session.log):
        data = event.get("data") or {}
        if event.get("type") == EVENT and data.get("event_id") == event_id:
            if data.get("signature") != signature or data.get("world_id") != world or data.get("unit_id") != str(agent.unit_id):
                raise ValueError("角色卡事件编号已用于其他内容")
            return {"recorded": True, "duplicate": True, "state": snapshot(agent, world, personas_root)}
    before = snapshot(agent, world, personas_root)
    if before["projection"]["conflict"]:
        raise ValueError("自动角色卡文本已被人工修改，保留原文并停止覆盖")
    if params.get("expected_etag") != before["etag"]:
        raise ValueError("角色卡修订已经变化，请重新读取")
    revision = before["revision"] + 1
    data = {"plugin": PLUGIN, "world_id": world, "unit_id": str(agent.unit_id),
            "event_id": event_id, "signature": signature, "revision": revision,
            "etag": _digest(_encoded([world, str(agent.unit_id), revision, signature])),
            "text": text, "card": json.loads(_encoded(payload))}
    agent.session.append(EVENT, data)
    return {"recorded": True, "duplicate": False, "state": snapshot(agent, world, personas_root)}
