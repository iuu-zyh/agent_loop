"""config/plugin_loader — 用户插件的发现与加载（接口层三期）。

## 它做什么

从用户数据根 `plugins/<id>/` 发现插件，**只加载 config.plugins.enabled 显式列出的**，
读 `plugin.json` 清单 → 动态 import `entry.py` → 调 `register(host)` 让插件注册 ToolSpec。
注册进注册表后，插件工具自动接好全部接线点（一期/二期的机制）。

## 四条安全边界（插件 = 任意代码，信任级别同 mod 本体）

1. **显式启用**：enabled 之外的目录一律不碰（知情同意）。默认空 = 零插件 = 零回归。
2. **失败隔离**：单个插件加载/注册异常 → 记日志 + 跳过，绝不拖垮内置工具表或启动。
3. **留痕**：每个加载的插件打 id/version/path/sha256；--selftest 可列出。
4. **版本闸**：manifest 的 api_version 必须在支持范围内，不符拒载。

## 时序铁律

装配期一次性加载（注册表 ensure_loaded 内，先于 SystemPrompt 读工具表）。
工具表进前缀缓存 hash，**会话中途不增删** —— 启停插件需重启 Python（现有 shutdown→Relaunch）。

## 插件目录布局

    <数据根>/plugins/<id>/
        plugin.json   # {"id","version","api_version","entry","name"?,"description"?}
        entry.py      # def register(host): host.register_tool(ToolSpec(...))

插件只能 import 标准库 + exe 已 bundled 的模块 + 自带 vendored 纯 Python 依赖（无 pip）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import log_setup
from . import paths as _paths

log = log_setup.get_logger(__name__)

#: 插件 API 版本（manifest.api_version 必须等于它）。注册表接线形状变了就升它。
PLUGIN_API_VERSION = 1

#: 已加载插件的留痕（id → {version, path, sha256}），供 --selftest / 诊断列出。
LOADED: Dict[str, Dict[str, Any]] = {}


def plugins_root() -> Path:
    """插件根目录 = <用户数据根>/plugins（与 config/prompts/logs 同源）。"""
    return _paths.data_root() / "plugins"


def _read_manifest(pdir: Path) -> Optional[Dict[str, Any]]:
    mf = pdir / "plugin.json"
    if not mf.is_file():
        log.warning("插件 %s 缺 plugin.json，跳过", pdir.name)
        return None
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
    except Exception as e:
        log.warning("插件 %s 的 plugin.json 解析失败，跳过：%s", pdir.name, e)
        return None
    if not isinstance(data, dict):
        log.warning("插件 %s 的 plugin.json 不是对象，跳过", pdir.name)
        return None
    return data


def _validate_manifest(mf: Dict[str, Any], pdir: Path) -> Optional[str]:
    """返回错误原因（None = 合格）。fail-closed：缺关键字段/版本不符一律拒载。"""
    pid = mf.get("id")
    if not pid or not isinstance(pid, str):
        return "缺 id"
    if pid != pdir.name:
        return f"id({pid}) 与目录名({pdir.name}) 不符"
    if not mf.get("version"):
        return "缺 version"
    if mf.get("api_version") != PLUGIN_API_VERSION:
        return f"api_version={mf.get('api_version')} 不支持（需 {PLUGIN_API_VERSION}）"
    entry = mf.get("entry")
    if not entry or not isinstance(entry, str):
        return "缺 entry"
    if not (pdir / entry).is_file():
        return f"entry 文件不存在: {entry}"
    return None


class PluginHost:
    """给插件 register() 的门面：只暴露注册工具这一个口（最小权限）。"""

    def __init__(self, registry: Any, plugin_id: str):
        self._registry = registry
        self.plugin_id = plugin_id

    def register_tool(self, spec: Any) -> None:
        """注册一个 ToolSpec（扩展工具）。名字建议带 x_ 前缀避与内置冲突。"""
        self._registry.register(spec)


def _load_one(registry: Any, pid: str, root: Path) -> bool:
    pdir = root / pid
    if not pdir.is_dir():
        log.warning("启用的插件 %s 目录不存在（%s），跳过", pid, pdir)
        return False
    mf = _read_manifest(pdir)
    if mf is None:
        return False
    err = _validate_manifest(mf, pdir)
    if err:
        log.warning("插件 %s 清单不合格，拒载：%s", pid, err)
        return False
    entry_path = pdir / mf["entry"]
    try:
        sha = hashlib.sha256(entry_path.read_bytes()).hexdigest()[:16]
        mod_name = f"agent_loop_plugin_{pid}"
        spec = importlib.util.spec_from_file_location(mod_name, entry_path)
        if spec is None or spec.loader is None:
            log.warning("插件 %s 无法构造 import spec，跳过", pid)
            return False
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        spec.loader.exec_module(module)
        register = getattr(module, "register", None)
        if not callable(register):
            log.warning("插件 %s 的 entry 没有 register(host) 函数，跳过", pid)
            return False
        host = PluginHost(registry, pid)
        register(host)
    except Exception as e:
        log.warning("插件 %s 加载/注册失败（已隔离，不影响内置）：%s", pid, e, exc_info=True)
        sys.modules.pop(f"agent_loop_plugin_{pid}", None)
        return False
    LOADED[pid] = {"version": mf.get("version"), "path": str(pdir), "sha256": sha}
    log.info("插件已加载：%s v%s（api=%s，entry sha256=%s，%s）",
             pid, mf.get("version"), mf.get("api_version"), sha, pdir)
    return True


def load_enabled(registry: Any, enabled: Optional[List[str]] = None,
                 root: Optional[Path] = None) -> List[str]:
    """加载显式启用的插件。返回成功加载的 id 列表。

    `enabled` 缺省读 config.plugins.enabled；`root` 缺省用用户数据根 plugins/。
    测试可注入两者。整体异常不抛（失败隔离）。
    """
    loaded: List[str] = []
    try:
        if enabled is None:
            from .config_loader import load_config
            enabled = (load_config().get("plugins") or {}).get("enabled") or []
        if root is None:
            root = plugins_root()
        if not enabled:
            return loaded
        if not root.is_dir():
            log.warning("启用了插件 %s 但插件根目录不存在（%s）", enabled, root)
            return loaded
        for pid in enabled:
            if not isinstance(pid, str) or not pid:
                continue
            if pid in LOADED:
                continue   # 幂等：已加载不重复
            try:
                if _load_one(registry, pid, root):
                    loaded.append(pid)
            except Exception as e:
                log.warning("插件 %s 加载异常（已隔离）：%s", pid, e, exc_info=True)
    except Exception as e:
        log.warning("插件加载整体异常（已隔离，内置工具表不受影响）：%s", e, exc_info=True)
    return loaded


def reset_for_test() -> None:
    LOADED.clear()