"""C# 工具注册表的**接线点**契约（接口层二期，Python 侧源码级核对）。

C# 纯核的行为由 `csharp/tests/ToolRegistryCoreTests` 钉（内置元数据 == 旧表 + 扩展按 kind 接线）。
本文件钉的是**接线**：C# 各消费方真的改读了注册表，而不是另留一份硬编码清单。
每条对应一个"漏接就静默出错"的消费点；判据是接线行为，不是锁字面量。

跨语言对账（C# 动作集合 == Python ACTION_TOOLS）仍在 test_tool_group_consistency.py。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CS = ROOT / "csharp"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _method_body(src: str, sig: str) -> str:
    i = src.index(sig)
    j = src.index("{", i)
    depth, k = 0, j
    while k < len(src):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                return src[j:k + 1]
        k += 1
    raise AssertionError("方法体未闭合：" + sig)


def test_dispatcher_reads_registry():
    # 分发经注册表取执行器（不再写 switch）
    src = _read(CS / "tools" / "ToolExecutor.cs")
    body = _method_body(src, "public JObject Execute(string name, JObject args)")
    assert "ToolRegistry.Executor(name)" in body
    assert 'case "inspect_unit"' not in body, "分发仍留着硬编码 switch"


def test_busy_gate_reads_registry():
    # ToolExecutor 的忙碌/排队闸 IsActionTool 读注册表
    src = _read(CS / "tools" / "ToolExecutor.cs")
    body = _method_body(src, "private static bool IsActionTool(string name)")
    assert "ToolRegistry.IsAction(name)" in body


def test_battle_gate_falls_back_to_registry():
    # BattleFlowCore.Grade 表外工具查注册表（内置仍走硬编码表，零变化）
    src = _read(CS / "state" / "BattleFlowCore.cs")
    body = _method_body(src, "public static ToolVerdict Grade(string toolName, string op)")
    assert "ToolRegistryCore.Default.Grade(toolName, op)" in body


def test_action_watcher_reads_registry():
    # 完成开窗闸读注册表，手抄清单已删
    src = _read(CS / "tools" / "ActionWatcher.cs")
    body = _method_body(src, "internal static bool IsActionTool(string name)")
    assert "ToolRegistry.Core.IsAction(name)" in body
    assert "HashSet<string> ActionTools" not in src, "ActionWatcher 仍留着手抄清单"


def test_describe_action_falls_back_to_registry_verb():
    # 排队/完成通知的人话动词：扩展工具查注册表动词模板
    src = _read(CS / "tools" / "ToolExecutor.cs")
    body = _method_body(src, "private static string DescribeAction(string name, JObject args)")
    assert "ToolRegistry.Meta(name)" in body
    assert "meta.Verb" in body


def test_builtin_meta_matches_python_tool_order():
    # 注册表内置元数据覆盖 Python TOOL_ORDER（双端工具集成对）
    from agent_loop.tools import schemas
    src = _read(CS / "tools" / "ToolRegistryCore.cs")
    m = re.search(r"RegisterBuiltinMeta\(\)\s*\{(.*?)\n        \}", src, re.S)
    assert m
    names = set(re.findall(r'Add\("([^"]+)"', m.group(1)))
    assert names == set(schemas.TOOL_ORDER), (
        f"C# 注册表内置 {sorted(names)} != Python TOOL_ORDER {sorted(schemas.TOOL_ORDER)}")


def test_extension_confirm_segment_exists():
    # 扩展工具通用确认段（+220）已登记 —— 扩展工具弹确认窗复用 DramaGate 反馈链的前提
    src = _read(CS / "game" / "ModIds.cs")
    assert re.search(r"DramaExtensionBase\s*=\s*Mod\s*\+\s*220", src), "缺扩展工具通用确认段"


def test_extension_action_defaults_to_queue_in_core():
    # 纯核：扩展动作工具未声明战斗处置 → 保守 Queue（绝不默认放行改世界）
    src = _read(CS / "tools" / "ToolRegistryCore.cs")
    assert "meta.Battle == BattlePolicy.Pass" in src
    assert "meta.Battle = BattlePolicy.Queue" in src