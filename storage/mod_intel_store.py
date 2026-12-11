"""mod_intel_store — 其他模组情报的唯一落盘口（玩家开关控制，默认关）

定位（对标 contacts_store 的哲学）：`<storage_root>/mod_intel.json` 的唯一读写口。
**全局而非按存档**：装了哪些模组是机器级事实，换存档不变；按存档分档反而会让
新档"失忆"，而重新扫描要玩家再点一次开关。

内容边界（预算纪律，12-11 拍板）：
- 条数上限 40（再多说明有异常循环，截断并记日志）；
- 每条 description ≤ 300 字（进 L1 身份段的总量另有 ≤300 字的二次预算）；
- 只存"身份性事实"（名字/作者/版本/一句话描述/类型），剧情细节走查询工具。

认识等级（12-11 用户拍板，按人认识世界的方式建模）：
- `public`（共识）：人尽皆知的事实，NPC 当常识谈；
- `rumor`（传闻，默认）：模糊耳闻——被动知识，不主动提、玩家先谈或亲眼遇到才谈；
- `hidden`（保密）：AI 完全不知道（列表/摘要/工具全滤除，且不知道"有东西被隐藏"）。
"亲身经历"刻意**不在注入之列**——NPC 在游戏里真遇到相关人物事物时，走它自己的
经历与账本，那才是第一手知识；注入只负责"共识"与"耳闻"两级。

开关语义：`enabled` 由装配层从 config 同步（`set_enabled`）。关闭时
`summary_text()` 恒空、查询工具返回"玩家未开启"——数据留在盘上（重开不用重扫），
只是不进模型上下文。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import log_setup

log = log_setup.get_logger(__name__)

MOD_INTEL_FILE = "mod_intel.json"
MAX_MODS = 40
DESC_MAX = 300
SUMMARY_MAX = 300          # L1 身份段总预算（≈200 token，稳定不变走缓存）

VIS_LEVELS = ("public", "rumor", "hidden")

# 自律指令（世界观防污染闸①）：传闻级是**被动知识**——不主动提、玩家先谈
# 或亲眼遇到才谈、不知道"模组"这个词。没有这句，模型会拿清单名字在闲聊里剧透。
DISCIPLINE_TAIL = ("传闻的部分你并未亲眼见过，不要主动提起；"
                   "只有玩家先谈到或你亲眼遇到相关人物事物时才可谈及，也不知道「模组」这个词。")


class ModIntelService:
    """模组情报服务（mod_intel.json 读写 + 分级摘要 + 明细查询）。"""

    def __init__(self, storage_root: str):
        self._root = Path(os.path.expanduser(storage_root))
        self._path = self._root / MOD_INTEL_FILE
        self.enabled = False
        # {模组名: public|hidden}；缺省 = rumor（默认级不写键，盘上干净）
        self._vis: Dict[str, str] = {}
        self._cache: Optional[List[Dict[str, Any]]] = None
        self._summary: str = ""

    # ---------- 开关 ----------

    def set_enabled(self, on: bool) -> None:
        self.enabled = bool(on)

    # ---------- 写侧（C# 扫描器上行） ----------

    def save_mods(self, items: Any) -> Dict[str, Any]:
        """整体替换模组清单（幂等，扫描一次写一次）。异形条目跳过不抛；
        已消失模组的等级条目一并清掉（不留孤儿键）。"""
        if not isinstance(items, list):
            raise ValueError("save_mod_intel 的 items 必须是数组")
        out: List[Dict[str, Any]] = []
        seen = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()[:64]
            if not name or name in seen:
                continue
            seen.add(name)
            rec: Dict[str, Any] = {
                "name": name,
                "author": str(it.get("author") or "").strip()[:64],
                "version": str(it.get("version") or "").strip()[:32],
                "desc": str(it.get("desc") or "").strip()[:DESC_MAX],
                "kind": str(it.get("kind") or "melon").strip()[:16],
            }
            out.append(rec)
            if len(out) >= MAX_MODS:
                log.info("模组情报截断到 %d 条（原始 %d 条）", MAX_MODS, len(items))
                break
        names = {m["name"] for m in out}
        self._vis = {k: v for k, v in self._vis.items() if k in names}
        self._write(out)
        return {"saved": True, "count": len(out)}

    def set_visibility(self, name: str, level: str) -> Dict[str, Any]:
        """世界观闸②（三态）：public=共识 / rumor=传闻 / hidden=保密。
        数据始终留盘，只改 AI 的认识等级。"""
        nm = str(name or "").strip()
        if not nm:
            raise ValueError("name 不能为空")
        if level not in VIS_LEVELS:
            raise ValueError(f"level 必须是 {VIS_LEVELS}")
        mods = self._load()
        if not any(m["name"] == nm for m in mods):
            raise ValueError(f"没有名为「{nm}」的模组记录")
        prev = self._vis.get(nm, "rumor")
        if level == "rumor":
            self._vis.pop(nm, None)
        else:
            self._vis[nm] = level
        self._write(mods)
        return {"name": nm, "visibility": level, "changed": prev != level}

    def _write(self, mods: List[Dict[str, Any]]) -> None:
        data = {"version": 1, "count": len(mods), "mods": mods, "visibility": dict(self._vis)}
        self._root.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)
        self._cache = mods
        self._summary = self._build_summary(mods)

    # ---------- 读侧 ----------

    def list_mods(self) -> List[Dict[str, Any]]:
        """全量（含保密的），每条带 `visibility` 给面板画点；
        AI 侧（摘要/工具）看不见 hidden 级。"""
        out = []
        for m in self._load():
            e = dict(m)
            e["visibility"] = self._vis.get(m["name"], "rumor")
            out.append(e)
        return out

    def detail(self, name: str) -> Optional[Dict[str, Any]]:
        nm = str(name or "").strip()
        # 先 _load（顺带恢复 _vis），再判可见性——顺序反了会让新实例
        # 把保密模组当成可见（`_vis` 还没从盘上读回来）。
        mods = self._load()
        if self._vis.get(nm) == "hidden":
            return None
        for m in mods:
            if m["name"] == nm:
                e = dict(m)
                e["visibility"] = self._vis.get(nm, "rumor")
                return e
        return None

    def summary_text(self) -> str:
        """L1 模组志正文（关闭或无数据 → 空串 = 段不发）。
        新实例首次调用要先过一遍 `_load`——`_summary` 是加载时算的。"""
        if not self.enabled:
            return ""
        if self._cache is None:
            self._load()
        return self._summary

    # ---------- 内部 ----------

    def _load(self) -> List[Dict[str, Any]]:
        if self._cache is not None:
            return self._cache
        out: List[Dict[str, Any]] = []
        data: Dict[str, Any] = {}
        try:
            raw = self._path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("mods"), list):
                for it in data["mods"]:
                    if not isinstance(it, dict):
                        continue
                    name = str(it.get("name") or "").strip()
                    if name:
                        out.append({
                            "name": name[:64],
                            "author": str(it.get("author") or "")[:64],
                            "version": str(it.get("version") or "")[:32],
                            "desc": str(it.get("desc") or "")[:DESC_MAX],
                            "kind": str(it.get("kind") or "melon")[:16],
                        })
        except FileNotFoundError:
            pass
        except Exception:
            log.warning("模组情报读取失败（%s）→ 视为空表", self._path, exc_info=True)
        vis = data.get("visibility") if isinstance(data, dict) else None
        self._vis = ({str(k): v for k, v in vis.items() if v in VIS_LEVELS}
                     if isinstance(vis, dict) else {})
        # 旧格式迁移（12-11 当日短暂存在过 hidden 名单）：hidden → 保密级
        hid = data.get("hidden") if isinstance(data, dict) else None
        if isinstance(hid, list):
            for x in hid:
                if str(x).strip():
                    self._vis.setdefault(str(x).strip(), "hidden")
        self._cache = out
        self._summary = self._build_summary(out)
        return out

    def _build_summary(self, mods: List[Dict[str, Any]]) -> str:
        """按认识等级压成一段 ≤300 字的世界观陈述（NPC 视角措辞）：
        共识级写"世间通行常识"，传闻级写"模糊传闻"，保密级不出现。
        预算内尽量多列；超预算的名字交给查询工具。"""
        if not mods:
            return ""
        pub = [m for m in mods if self._vis.get(m["name"]) == "public"]
        rum = [m for m in mods if self._vis.get(m["name"], "rumor") == "rumor"]
        if not pub and not rum:
            return ""
        budget = SUMMARY_MAX - len(DISCIPLINE_TAIL) - 4
        parts: List[str] = []
        used = 0

        def fits(seg: str) -> bool:
            return used + len(seg) + (2 if parts else 0) <= budget

        for m in pub:
            if not fits(m["name"]):
                parts.append("……")
                break
            parts.append(m["name"])
            used += len(m["name"]) + (2 if len(parts) > 1 else 0)
        pub_text = ("世间通行常识：" + "、".join(parts) + "。") if parts else ""
        parts = []
        used = len(pub_text) + 1 if pub_text else 0
        for m in rum:
            # ★ 传闻级只列名字，不带描述（12-11 用户点破："听过但没用过，就不知道
            # 具体功能"）——把 desc 注进传闻段等于让 NPC 光听说名字就知道法宝是干嘛的。
            # 功能细节的正规来源只有两个：共识级的工具查询、游戏里的亲身经历。
            seg = m["name"]
            if not fits(seg):
                parts.append("……")
                break
            parts.append(seg)
            used += len(seg) + (2 if len(parts) > 1 else 0)
        rum_text = ("近来有些模糊传闻：" + "、".join(parts) + "。") if parts else ""
        text = " ".join(x for x in (pub_text, rum_text, DISCIPLINE_TAIL) if x)
        return text[:SUMMARY_MAX]
