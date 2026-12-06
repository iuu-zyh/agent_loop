"""tools/registry — 工具注册表：一个工具的**全部接线点**收敛成一份 ToolSpec。

## 为什么要有它

新增一个工具过去要手改十几处（schemas 的四份清单 / unit_refs 的指人表 / catalog 的
目录与豁免 / text_render 的渲染器 / room_flow 的群聊特判 / dialogue_agent 的忙碌闸与
落定特判 / bridge 的桩 / system_prompt 的装配），漏一处就**静默**出错（忙时放行动作、
群里绕过同意、模型填了参数没人读……）。本模块把"一个工具是什么"收敛成一份 `ToolSpec`，
各消费方改读注册表 —— **新增扩展工具只需注册一份 spec，按 kind 自动接好全部闸门**。

## 分层（与仓库既有方法论同构）

- 本模块是**纯核**：零项目依赖（不 import schemas/unit_refs/…），可独立单测。
- 内置 10 工具的 spec 由 `builtin_tools.py` 从既有单一来源（schemas/unit_refs/catalog/
  text_render）**聚合**而来 —— 那几份文件仍是各自关注点的住所，本模块不复制它们。
- 扩展工具（插件）直接构造 ToolSpec 注册，`kind` 必填，闸门策略按 kind 取保守默认。

## 两条铁律

1. **内置行为零变化**：内置 spec 的每个字段都从既有数据派生，消费方读注册表得到的值
   与改造前逐字一致。注册表是"聚合视图"，不是"第二份真相"。
2. **扩展默认保守**：动作类扩展工具未声明群聊策略时默认 block（不许绕过同意直接改世界），
   忙碌闸按 kind 拦（与内置动作工具同口径）。声明放开是显式动作，不是默认。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

#: 工具类型：只读（不改世界、不弹窗，玩家忙碌时仍允许）/ 动作（改世界或弹窗，忙碌时拦）。
READONLY = "readonly"
ACTION = "action"

#: 群聊策略：direct=照常走（无合意语义）/ block=群里拦下 / proposal=走提案制（内置四类专用）。
ROOM_DIRECT = "direct"
ROOM_BLOCK = "block"
ROOM_PROPOSAL = "proposal"


@dataclass
class ToolSpec:
    """一个工具的全部接线点。`name`/`schema`/`kind` 必填，其余按 kind 取默认。

    person_args: ((参数键, 注入键), …) —— 指人参数 → harness 注入的精确 id 键。
    renderer:    (args, data) -> str|None —— 结果润色（None=回退全量 JSON）。
    catalog:     侧边栏条目列表（空=不展示，需在 unlisted_reason 写明理由）。
    room_policy: 群聊闸门策略（见上）。动作类默认 block。
    executor:    (ctx, args) -> res —— 本地执行器（纯 Python/组合工具）；None=走 C# 桥。
    post_execute:(agent, args, res) -> None —— 落定钩子（捎话投递 / movement 置脏等）。
    mock:        (bridge, args) -> res —— 脱机桩（StubGameBridge 用）。
    """
    name: str
    schema: Dict[str, Any]
    kind: str
    person_args: Tuple[Tuple[str, str], ...] = ()
    renderer: Optional[Callable[..., Optional[str]]] = None
    catalog: Tuple[Dict[str, Any], ...] = ()
    unlisted_reason: str = ""
    room_policy: Optional[str] = None
    executor: Optional[Callable[..., Any]] = None
    settle: Optional[Callable[..., None]] = None
    post_execute: Optional[Callable[..., None]] = None
    mock: Optional[Callable[..., Any]] = None
    order: int = 999
    builtin: bool = False

    def __post_init__(self) -> None:
        if self.kind not in (READONLY, ACTION):
            raise ValueError(f"工具 {self.name} 的 kind 必须是 {READONLY}/{ACTION}，得到 {self.kind!r}")
        if not isinstance(self.schema, dict) or not self.schema.get("function"):
            raise ValueError(f"工具 {self.name} 的 schema 缺 function 块")
        # 群聊策略：未声明（None）时按 kind 取默认 —— 只读 direct、动作 block（保守，
        # 绝不默认放行改世界）。显式声明的值（含 direct）原样保留：放开是显式动作。
        if self.room_policy is None:
            self.room_policy = ROOM_BLOCK if self.kind == ACTION else ROOM_DIRECT
        if self.room_policy not in (ROOM_DIRECT, ROOM_BLOCK, ROOM_PROPOSAL):
            raise ValueError(f"工具 {self.name} 的 room_policy 非法：{self.room_policy!r}")

    @property
    def is_action(self) -> bool:
        return self.kind == ACTION


class ToolRegistry:
    """工具注册表（进程级单例）。消费方一律经它取派生视图，不再各读一份散落清单。"""

    def __init__(self) -> None:
        self._specs: Dict[str, ToolSpec] = {}
        self._loaded = False

    # ---------- 注册 ----------
    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"工具 {spec.name} 重复注册（一个名字只能有一份 spec）")
        self._specs[spec.name] = spec

    def ensure_loaded(self) -> "ToolRegistry":
        """懒加载内置 spec（幂等）。消费方取视图前调一次，避免 import 期循环。

        内置注册完成后加载用户插件（接口层三期）—— 必须先于 SystemPrompt 读工具表，
        插件工具才能进模型工具表。插件加载失败隔离，绝不影响内置（见 plugin_loader）。
        """
        if not self._loaded:
            self._loaded = True   # 先置位：builtin_tools 内部若再触发 ensure_loaded 不会递归
            from . import builtin_tools
            builtin_tools.register_builtin(self)
            try:
                from ..config import plugin_loader
                plugin_loader.load_enabled(self)
            except Exception:
                # 插件加载整体异常也不拖垮内置工具表（失败隔离的最后一道）
                pass
        return self

    def reset_for_test(self) -> None:
        self._specs.clear()
        self._loaded = False

    # ---------- 查询 ----------
    def get(self, name: str) -> Optional[ToolSpec]:
        self.ensure_loaded()
        return self._specs.get(name)

    def names(self) -> List[str]:
        self.ensure_loaded()
        return sorted(self._specs, key=lambda n: self._specs[n].order)

    def all_specs(self) -> List[ToolSpec]:
        return [self._specs[n] for n in self.names()]

    # ---------- 派生视图（内置部分与改造前逐字一致）----------
    def tool_order(self) -> List[str]:
        return self.names()

    def readonly_tools(self) -> List[str]:
        return [s.name for s in self.all_specs() if s.kind == READONLY]

    def action_tools(self) -> List[str]:
        return [s.name for s in self.all_specs() if s.kind == ACTION]

    def all_schemas(self) -> List[Dict[str, Any]]:
        return [s.schema for s in self.all_specs()]

    def schema_map(self) -> Dict[str, Dict[str, Any]]:
        return {s.name: s.schema for s in self.all_specs()}

    def person_args(self) -> Dict[str, Tuple[Tuple[str, str], ...]]:
        return {s.name: s.person_args for s in self.all_specs() if s.person_args}

    def reserved_arg_keys(self) -> Tuple[str, ...]:
        keys = {idk for s in self.all_specs() for (_a, idk) in s.person_args}
        keys |= {"initiator", "initiator_id"}
        return tuple(sorted(keys))

    def renderer(self, name: str) -> Optional[Callable[..., Optional[str]]]:
        s = self.get(name)
        return s.renderer if s else None

    def room_policy(self, name: str) -> str:
        s = self.get(name)
        if s is None:
            return ROOM_BLOCK   # 未知工具：保守拦（绝不静默放行）
        return s.room_policy

    def executor(self, name: str) -> Optional[Callable[..., Any]]:
        s = self.get(name)
        return s.executor if s else None

    def post_execute(self, name: str) -> Optional[Callable[..., None]]:
        s = self.get(name)
        return s.post_execute if s else None

    def settle(self, name: str) -> Optional[Callable[..., None]]:
        s = self.get(name)
        return s.settle if s else None


#: 进程级单例。消费方 `from .registry import REGISTRY` 后取视图。
REGISTRY = ToolRegistry()