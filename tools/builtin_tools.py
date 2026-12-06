"""tools/builtin_tools — 把内置 10 工具**聚合**成 ToolSpec 注册进注册表。

本模块不复制任何契约：schema 来自 `schemas`、指人表来自 `unit_refs`、目录来自 `catalog`、
渲染器来自 `text_render` —— 那几份文件仍是各自关注点的唯一住所。这里只做"装配"：
把它们按工具名拼成一份 spec，并把过去散落在 `dialogue_agent` 里的两个工具名特判
（movement 置脏 L1 / chuan_hua 投递）收编为 spec 的 `post_execute` 钩子。

新增**扩展**工具不必动这里：直接构造 ToolSpec 注册即可（见 registry 文件头）。
"""
from __future__ import annotations

from typing import Any, Dict

from . import schemas, unit_refs, catalog, text_render
from .registry import ToolSpec, ToolRegistry, READONLY, ACTION, ROOM_DIRECT, ROOM_PROPOSAL


def _movement_post(agent: Any, args: Dict[str, Any], res: Any) -> None:
    """movement 真实生效会翻转 same_grid：置脏让下一步 L1 强制刷新。

    收编自 dialogue_agent 的 `name == "movement"` 特判（行为逐字一致）。
    """
    if isinstance(res, dict) and res.get("success"):
        agent._turn_ctx_dirty = True


def _mail_post(agent: Any, args: Dict[str, Any], res: Any) -> None:
    """social_relation op=chuan_hua 的投递（收编自 dialogue_agent._settle_mail）。"""
    agent._settle_mail("social_relation", args, res)


def register_builtin(reg: ToolRegistry) -> None:
    """把内置 10 工具注册进 reg（幂等由 reg.register 的重复检查保证）。"""
    # 目录条目按工具名归组（catalog.rows() 是摊平的全部条目，含 tool 键）。
    cat_by_tool: Dict[str, list] = {}
    for it in catalog.rows():
        cat_by_tool.setdefault(it.get("tool", ""), []).append(it)

    # 群聊提案制只覆盖这四类（room_flow.judge_proposal）；其余内置工具 direct。
    proposal_tools = {"social_relation", "economy_item", "item_acquire", "trade"}

    for order, name in enumerate(schemas.TOOL_ORDER):
        kind = READONLY if name in schemas.READONLY_TOOLS else ACTION
        renderer = text_render._RENDERERS.get(name)
        settle = None
        post = None
        if name == "movement":
            post = _movement_post
        elif name == "social_relation":
            settle = _mail_post
        reg.register(ToolSpec(
            name=name,
            schema=schemas._ALL_MAP[name],
            kind=kind,
            person_args=unit_refs.PERSON_ARGS.get(name, ()),
            renderer=renderer,
            catalog=tuple(cat_by_tool.get(name, ())),
            unlisted_reason=catalog.UNLISTED.get(name, ""),
            room_policy=ROOM_PROPOSAL if name in proposal_tools else ROOM_DIRECT,
            settle=settle,
            post_execute=post,
            order=order,
            builtin=True,
        ))