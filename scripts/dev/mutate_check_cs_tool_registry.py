#!/usr/bin/env python3
"""变异验证 —— C# 工具注册表（接口层二期）的接线点。

两层各锁一半：
  · C# 纯核（ToolRegistryCoreTests）：元数据驱动的战斗处置/忙碌闸/保守默认；
  · Python 源码契约（test_cs_tool_registry_contract.py）：各消费方真的改读了注册表。

验收标准不是"跑绿了"，而是"把每个接线点逐个回退，对应测试真的变红"。
用法：python3 scripts/dev/mutate_check_cs_tool_registry.py
注意：会临时改源码再还原（guard 保险绳），末行应是"全部变异都被捕获"。
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mutate_lib  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "csharp" / "tools" / "ToolRegistryCore.cs"
REG = ROOT / "csharp" / "tools" / "ToolRegistry.cs"
EXECUTOR = ROOT / "csharp" / "tools" / "ToolExecutor.cs"
BATTLE = ROOT / "csharp" / "state" / "BattleFlowCore.cs"
WATCHER = ROOT / "csharp" / "tools" / "ActionWatcher.cs"
MODIDS = ROOT / "csharp" / "game" / "ModIds.cs"
RUNNER = ROOT / "scripts" / "dev" / "run_csharp_tests.py"
CS_PROJ = "ToolRegistryCoreTests"
PY_CONTRACT = "tests/test_cs_tool_registry_contract.py"

# (说明, 文件, 原文, 变异, 期望命中关键字)
CS_MUTATIONS = [
    ("① 扩展动作默认放行（不保守 Queue）", CORE,
     "meta.Battle = BattlePolicy.Queue;", "meta.Battle = BattlePolicy.Pass;",
     "扩展动作默认战斗处置"),
    ("② 内置 world_ai_action 的 attack 不再拒绝", CORE,
     'new[] { "attack", "spar" }', 'new[] { "spar" }',
     "内置 Grade world_ai_action:attack"),
    ("③ team 误进忙碌闸（破坏既存差异）", CORE,
     'Add("team", ToolKind.Action, BattlePolicy.Pass, null, null, "组队", false)',
     'Add("team", ToolKind.Action, BattlePolicy.Pass, null, null, "组队", true)',
     "忙碌闸不含 team"),
    ("④ 只读 inspect_unit 误判动作", CORE,
     'Add("inspect_unit", ToolKind.Readonly', 'Add("inspect_unit", ToolKind.Action',
     "忙碌闸不含只读 inspect_unit"),
]

PY_MUTATIONS = [
    ("⑤ 分发不查注册表", EXECUTOR,
     "var executor = ToolRegistry.Executor(name);", "var executor = (IToolExecutor)null;",
     "test_dispatcher_reads_registry"),
    ("⑥ 忙碌闸不查注册表", EXECUTOR,
     "return ToolRegistry.IsAction(name);", "return false;",
     "test_busy_gate_reads_registry"),
    ("⑦ 战斗闸表外不查注册表", BATTLE,
     "return ToolRegistryCore.Default.Grade(toolName, op);", "return ToolVerdict.Pass;",
     "test_battle_gate_falls_back_to_registry"),
    ("⑧ 开窗闸不查注册表", WATCHER,
     "return !string.IsNullOrEmpty(name) && ToolRegistry.Core.IsAction(name);",
     "return !string.IsNullOrEmpty(name) && false;",
     "test_action_watcher_reads_registry"),
    ("⑨ 通用确认段被删", MODIDS,
     "internal const int DramaExtensionBase     = Mod + 220;",
     "internal const int DramaExtensionBase     = Mod + 999;",
     "test_extension_confirm_segment_exists"),
]

_BAK = Path(tempfile.gettempdir()) / "mutate_check_cs_tool_registry"


def _run_cs():
    p = _mutate_lib.run([sys.executable, str(RUNNER), "--only", CS_PROJ], cwd=str(ROOT),
                        capture_output=True, text=True, errors="replace")
    return p.returncode, p.stdout + p.stderr


def _run_py(node):
    p = _mutate_lib.run([sys.executable, "-m", "pytest", f"{PY_CONTRACT}::{node}", "-q", "--no-header"],
                        cwd=str(ROOT), capture_output=True, text=True, errors="replace")
    return p.returncode, p.stdout + p.stderr


def _check_set(label, mutations, run, baseline):
    print(f"\n=== {label} ===")
    files = sorted({m[1] for m in mutations})
    _mutate_lib.guard(files)
    _BAK.mkdir(exist_ok=True)
    for f in files:
        shutil.copy2(f, _BAK / f.name)
    rc, out = baseline()
    print("基线 exit=", rc)
    if rc != 0:
        print("★ 基线不绿：\n", out[-600:])
        return len(mutations) + 1
    bad = 0
    for name, path, old, new, expect in mutations:
        for f in files:
            shutil.copy2(_BAK / f.name, f)
        src = path.read_text(encoding="utf-8")
        if old not in src:
            print(f"✗ {name}: 锚点不存在（需更新脚本）")
            bad += 1
            continue
        path.write_text(src.replace(old, new, 1), encoding="utf-8")
        rc, out = run(expect)
        ok = rc != 0 and expect in out
        print(f"{'✓ 捕获' if ok else '✗ 漏网'} {name} → exit={rc} 命中[{expect}]={expect in out}")
        if not ok:
            bad += 1
    for f in files:
        shutil.copy2(_BAK / f.name, f)
    rc, out = baseline()
    print("还原后 exit=", rc)
    if rc != 0:
        print(f"★★ 还原失败！从 {_BAK} 手工恢复")
        return len(mutations) + 2
    return bad


def main() -> int:
    import os
    os.environ["MUTATE_PYTEST"] = "1"   # Python 契约测试有包内导入，强制走 pytest 会话
    bad = _check_set("C# 纯核（元数据驱动闸门）", CS_MUTATIONS, lambda e: _run_cs(), _run_cs)
    bad += _check_set("Python 接线契约（消费方读注册表）", PY_MUTATIONS, _run_py,
                      lambda: _run_py_all())
    total = len(CS_MUTATIONS) + len(PY_MUTATIONS)
    print(f"\n{total - bad}/{total} 条变异被捕获")
    if bad == 0:
        print("全部变异都被捕获 ✓")
        return 0
    return 1


def _run_py_all():
    p = _mutate_lib.run([sys.executable, "-m", "pytest", PY_CONTRACT, "-q", "--no-header"],
                        cwd=str(ROOT), capture_output=True, text=True, errors="replace")
    return p.returncode, p.stdout + p.stderr


if __name__ == "__main__":
    raise SystemExit(main())