#!/usr/bin/env python3
"""变异验证 —— 工具注册表的接线点（tests/test_tool_registry.py）。

验收标准不是"跑绿了"，而是"**把每个接线点逐个回退，对应测试真的变红**"。
每条变异对应一个"漏接就静默出错"的消费点：忙碌闸/群聊闸/身份注入/保留键/渲染/目录/
执行路由/结构校验/工具表。留着它，下次动注册表或任一消费方时一条命令重跑。

用法：
    python3 scripts/dev/mutate_check_tool_registry.py
注意：会临时改源码再还原（guard 保险绳），跑完末行应是"全部变异都被捕获"。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mutate_lib  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "tools" / "registry.py"
BUILTIN = ROOT / "tools" / "builtin_tools.py"
SCHEMAS = ROOT / "tools" / "schemas.py"
TEXT_RENDER = ROOT / "tools" / "text_render.py"
CATALOG = ROOT / "tools" / "catalog.py"
UNIT_REFS = ROOT / "tools" / "unit_refs.py"
DIALOGUE = ROOT / "agent" / "dialogue_agent.py"
ROOM_FLOW = ROOT / "room" / "room_flow.py"
BRIDGE = ROOT / "transport" / "bridge.py"
SYSTEM_PROMPT = ROOT / "agent" / "system_prompt.py"
TEST = "tests/test_tool_registry.py"

# (说明, 文件, 原文, 变异, 期望变红的测试关键字)
MUTATIONS = [
    ("① 忙碌闸不再按注册表动作集合（静默放行扩展动作）", DIALOGUE,
     "name in REGISTRY.action_tools()", "name in []",
     "test_extension_action_blocked_when_busy"),
    ("② 群聊闸对扩展动作不再 block（绕过同意）", REGISTRY,
     "self.room_policy = ROOM_BLOCK if self.kind == ACTION else ROOM_DIRECT",
     "self.room_policy = ROOM_DIRECT",
     "test_extension_action_defaults_to_room_block"),
    ("③ 身份注入不认注册表表（扩展指人参数失效）", DIALOGUE,
     "person_args=REGISTRY.person_args()", "person_args=None",
     "test_extension_person_id_injected_to_executor"),
    ("④ 保留键不认注册表（扩展注入键可被模型自带）", DIALOGUE,
     "reserved=REGISTRY.reserved_arg_keys()", "reserved=None",
     "test_extension_reserved_key_stripped_in_turn"),
    ("⑤ 渲染层不查注册表（扩展渲染器失效）", TEXT_RENDER,
     "fn = REGISTRY.renderer(name)", "fn = None",
     "test_extension_renderer_auto_wired"),
    ("⑥ 目录不收扩展条目（侧边栏看不见）", CATALOG,
     "out.extend(_extension_rows())", "pass",
     "test_extension_catalog_auto_wired"),
    ("⑦ 执行路由不走本地 executor（扩展工具落到 C# unknown）", BRIDGE,
     "executor = REGISTRY.executor(name)", "executor = None",
     "test_extension_readonly_executes_and_renders_in_turn"),
    ("⑧ 结构校验不认扩展工具", SCHEMAS,
     "spec = REGISTRY.get(name)", "spec = None",
     "test_extension_shape_error_auto_wired"),
    ("⑨ 工具表不装扩展工具（模型看不见）", SYSTEM_PROMPT,
     "for schema in REGISTRY.all_schemas():", "for schema in []:",
     "test_extension_loaded_into_system_prompt"),
    ("⑩ 内置 movement 置脏钩子被删（L1 不刷新）", BUILTIN,
     "post = _movement_post", "post = None",
     "test_builtin_settle_and_post_hooks_wired"),
    ("⑪ 内置 social_relation 捎话钩子被删", BUILTIN,
     "settle = _mail_post", "settle = None",
     "test_builtin_settle_and_post_hooks_wired"),
    ("⑫ 群聊闸末尾不按 room_policy（未知工具静默 pass）", ROOM_FLOW,
     "if REGISTRY.room_policy(name) == ROOM_BLOCK:", "if False:",
     "test_extension_room_gate_blocks_action"),
]


def main() -> int:
    os.environ["MUTATE_PYTEST"] = "1"   # 测试有 autouse fixture，走 pytest 会话
    _mutate_lib.guard([m[1] for m in MUTATIONS])
    # 基线：未变异必须全绿
    base = _mutate_lib.run([sys.executable, "-m", "pytest", TEST, "-q"],
                           cwd=str(ROOT), capture_output=True, text=True, errors="replace")
    if base.returncode != 0:
        print("基线未绿，先修测试再变异：\n" + base.stdout + base.stderr)
        return 1
    print("基线全绿 ✓\n")
    caught = 0
    for desc, path, old, new, want in MUTATIONS:
        src = path.read_text(encoding="utf-8")
        if old not in src:
            print(f"✗ {desc}：锚点不存在（源码已变？请更新脚本）")
            return 1
        path.write_text(src.replace(old, new, 1), encoding="utf-8")
        try:
            r = _mutate_lib.run([sys.executable, "-m", "pytest", TEST, "-q", "-k", want],
                                cwd=str(ROOT), capture_output=True, text=True, errors="replace")
        finally:
            path.write_text(src, encoding="utf-8")
        ok = r.returncode != 0
        caught += ok
        print(f"{'✓ 捕获' if ok else '✗ 漏网'} {desc}（{want}）")
        if not ok:
            print("   变异后测试仍绿 —— 该接线点没有被真正钉住！")
    print(f"\n{caught}/{len(MUTATIONS)} 条变异被捕获")
    if caught == len(MUTATIONS):
        print("全部变异都被捕获 ✓")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())