"""mod_intel_tools — query_mod_intel 本地工具（12-11 模组情报功能）

纯 Python 只读工具（kind=READONLY，执行走 RoutingGameBridge 的本地 executor，
不经 C# 桥）。**工具表恒定原则**（dialogue_agent 注释）：玩家关闭开关时
**不摘工具**（摘表会废服务商前缀缓存），而是 executor 返回明确 error——
模型知道"这功能玩家没开"，不会瞎猜。

schema 的 `mod` 参数留空 = 列全部；给了名字 = 查详情。名字匹配先精确后子串
（模型经常只记得半截名，"八荒因果"写成"因果"也要能中——子串命中多个时返回候选列表）。
"""

from __future__ import annotations

from typing import Any, Callable, Dict

from .registry import READONLY, REGISTRY, ToolSpec

TOOL_NAME = "query_mod_intel"


def _brief(m: Dict[str, Any]) -> Dict[str, Any]:
    """按认识等级裁剪：传闻级只给名字与类型（听过≠知道功能，12-11 用户拍板）；
    共识级才附一句话描述。功能细节的其余来源是游戏内亲身经历，不是这里。"""
    out = {"name": m["name"], "kind": m.get("kind", ""),
           "visibility": m.get("visibility", "rumor")}
    if out["visibility"] == "public":
        if m.get("desc"):
            out["desc"] = m["desc"]
        if m.get("author"):
            out["author"] = m["author"]
        if m.get("version"):
            out["version"] = m["version"]
    return out

_SCHEMA: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": ("查询此方天地所知的其他模组（外来造物）信息。mod 留空 = 列出全部；"
                        "填模组名 = 查它的详情（支持名字片段）。仅当玩家开启了"
                        "「读取其他模组信息」时可用。"),
        "parameters": {
            "type": "object",
            "properties": {
                "mod": {"type": "string", "description": "模组名或其片段；留空列全部"},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
}


def register_mod_intel_tool(service: Any, enabled_getter: Callable[[], bool]) -> None:
    """注册（幂等：重名直接跳过——注册表在 SystemPrompt 读表前懒加载，装配只跑一次，
    但测试/重连路径可能重复调用，宁可跳过不可抛）。"""
    if REGISTRY.get(TOOL_NAME) is not None:
        return

    def execute(ctx: Dict[str, Any], args: Dict[str, Any]) -> Dict[str, Any]:
        if not enabled_getter():
            return {"success": False,
                    "error": "玩家未开启「读取其他模组信息」，模组情报不可用（可在设置面板开启）"}
        name = str(args.get("mod") or "").strip()
        # 世界观闸②：保密级模组对 AI 完全不可见（列表与详情都滤掉，
        # 排除这件事本身也不告诉它——否则等于换个方式剧透）。
        mods = [m for m in service.list_mods() if m.get("visibility") != "hidden"]
        if not mods:
            return {"success": False, "error": "尚未扫描过模组（玩家开启开关后由面板发起扫描）"}
        if not name:
            return {"success": True, "data": {"mods": [_brief(m) for m in mods]}}
        for m in mods:
            if m["name"] == name:
                return {"success": True, "data": {"mod": _brief(m)}}
        hits = [_brief(m) for m in mods if name in m["name"]]
        if len(hits) == 1:
            return {"success": True, "data": {"mod": hits[0]}}
        if hits:
            return {"success": True, "data": {"candidates": hits,
                                              "note": "名字片段命中多个，请用完整名再查"}}
        return {"success": False, "error": f"没有名为「{name}」的模组记录"}

    def render(args: Dict[str, Any], data: Dict[str, Any]):
        if isinstance(data.get("mod"), dict):
            m = data["mod"]
            bits = [f"「{m['name']}」"]
            if m.get("visibility") == "public":
                bits.append("这是世间公认的事实")
            else:
                bits.append("只是听过这个名字，具体底细并不清楚")
            if m.get("kind"):
                bits.append("类型：" + ("游戏模组" if m["kind"] == "game" else "插件"))
            if m.get("author"):
                bits.append("作者：" + m["author"])
            if m.get("version"):
                bits.append("版本：" + m["version"])
            if m.get("desc"):
                bits.append(m["desc"])
            return "，".join(bits) + "。"
        rows = data.get("mods") or data.get("candidates")
        if isinstance(rows, list):
            line = "、".join(str(r.get("name") or "") for r in rows[:40])
            return ("已知的外来造物：" + line + "。"
                    + (f"（共 {len(rows)} 个）" if len(rows) > 1 else ""))
        return None

    REGISTRY.register(ToolSpec(
        name=TOOL_NAME,
        schema=_SCHEMA,
        kind=READONLY,
        executor=execute,
        renderer=render,
        # 侧边栏没有它的预设位（知识型工具，玩家不会点"查模组"发一句话）
        unlisted_reason="模组情报是知识查询，无台词驱动的场景；入口在设置面板侧边栏",
        order=980,
    ))
