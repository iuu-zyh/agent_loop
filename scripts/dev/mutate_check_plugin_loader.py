#!/usr/bin/env python3
"""变异验证 —— 插件发现/加载（接口层三期）的安全边界与接线点。

验收标准不是"跑绿了"，而是"把每条边界逐个回退，对应测试真的变红"。
用法：python3 scripts/dev/mutate_check_plugin_loader.py
注意：会临时改源码再还原（guard 保险绳），末行应是"全部变异都被捕获"。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mutate_lib  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LOADER = ROOT / "config" / "plugin_loader.py"
REGISTRY = ROOT / "tools" / "registry.py"
TEST = "tests/test_plugin_loader.py"

# (说明, 文件, 原文, 变异, 期望变红的测试)
# 注：entry 存在性 / register 可调用性这两处外层检查是**冗余防御**——即便拆掉，
# 内层 try-except 仍会隔离失败（由⑦覆盖）。故这里只攻击真正的保障点。
MUTATIONS = [
    ("① 启用列表失效（扫描全部目录而非仅 enabled）", LOADER,
     "if not enabled:\n            return loaded\n        if not root.is_dir():\n            log.warning(\"启用了插件 %s 但插件根目录不存在（%s）\", enabled, root)\n            return loaded\n        for pid in enabled:",
     "if not root.is_dir():\n            log.warning(\"插件根目录不存在（%s）\", root)\n            return loaded\n        for pid in [p.name for p in root.iterdir() if p.is_dir()]:",
     "test_unenabled_plugin_not_loaded"),
    ("② 版本闸失效（任意 api_version 都收）", LOADER,
     'if mf.get("api_version") != PLUGIN_API_VERSION:', "if False:",
     "test_api_version_mismatch_rejected"),
    ("③ id/目录名校验失效", LOADER,
     "if pid != pdir.name:", "if False:",
     "test_manifest_id_must_match_dir"),
    ("⑥ 注册表不自动加载插件", REGISTRY,
     "plugin_loader.load_enabled(self)", "pass",
     "test_auto_load_via_registry_ensure_loaded"),
    ("⑦ 失败不隔离（坏 entry 拖垮整体，拆内外两层）", LOADER,
     ['except Exception as e:\n        log.warning("插件 %s 加载/注册失败（已隔离，不影响内置）：%s", pid, e, exc_info=True)\n        sys.modules.pop(f"agent_loop_plugin_{pid}", None)\n        return False',
      'except Exception as e:\n                log.warning("插件 %s 加载异常（已隔离）：%s", pid, e, exc_info=True)'],
     ['except Exception as e:\n        raise',
      'except Exception as e:\n                raise'],
     "test_broken_entry_syntax_isolated"),
]


def main() -> int:
    os.environ["MUTATE_PYTEST"] = "1"
    _mutate_lib.guard([m[1] for m in MUTATIONS])
    base = _mutate_lib.run([sys.executable, "-m", "pytest", TEST, "-q"],
                           cwd=str(ROOT), capture_output=True, text=True, errors="replace")
    if base.returncode != 0:
        print("基线不绿：\n" + base.stdout[-800:])
        return 1
    print("基线全绿 ✓\n")
    caught = 0
    for desc, path, old, new, want in MUTATIONS:
        src = path.read_text(encoding="utf-8")
        # old/new 支持单个字符串或列表（列表 = 多处同时替换，用于穿透纵深防御）
        olds = old if isinstance(old, list) else [old]
        news = new if isinstance(new, list) else [new]
        mutated = src
        missing = False
        for o, n in zip(olds, news):
            if o not in mutated:
                print(f"✗ {desc}：锚点不存在（需更新脚本）")
                missing = True
                break
            mutated = mutated.replace(o, n, 1)
        if missing:
            return 1
        path.write_text(mutated, encoding="utf-8")
        try:
            r = _mutate_lib.run([sys.executable, "-m", "pytest", TEST, "-q", "-k", want],
                                cwd=str(ROOT), capture_output=True, text=True, errors="replace")
        finally:
            path.write_text(src, encoding="utf-8")
        ok = r.returncode != 0
        caught += ok
        print(f"{'✓ 捕获' if ok else '✗ 漏网'} {desc}（{want}）")
    print(f"\n{caught}/{len(MUTATIONS)} 条变异被捕获")
    if caught == len(MUTATIONS):
        print("全部变异都被捕获 ✓")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())