"""GameBridge — 游戏侧抽象（分层分权：DialogueAgent 只认此接口，不认 g.world）

职责边界：
- SystemPrompt 不认识 GameBridge，只存 DialogueAgent 给它的 L1 文本
- DialogueAgent 认识 GameBridge，负责每轮 preStep 取 L1（轮内缓存）、执行 tool_calls 时转调
- AgentLoop 只透传 bridge，不碰屉
- 具体实现：StubGameBridge(内存桩，脱离游戏可测) / WsGameBridge(真机 WS 单连接)
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional, Protocol

from .. import log_setup

log = log_setup.get_logger(__name__)


class GameBridge(Protocol):
    """游戏桥协议：只做两件事——给快照、执行工具"""

    def get_context(self, npc_id: str, roster: Optional[List[str]] = None,
                    roster_ids: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """取 L1 易变快照。返回 {"text": str, "raw": dict}，text 将写入 runtime:l1 context

        `roster` = **当前同席的其他人**（不含自己、不含玩家 —— 玩家恒在场，且另有「玩家」段
        详述其状态）。它是 Python 侧的真相（将来是 `Room.members`），C# 据此知道
        `raw.others[]` 里该放谁。

        分层：Python 只说"**该看谁**"，能不能解析成单位由 C# 说了算 —— 解析不到的项标
        `resolved:false` 回传，Python 据此把它从在场名单里剔除（死了/离场的人不该继续
        挂在「在场」段上）。

        `roster_ids` = `{名字 → unitID}`，同席者的**精确身份**（来自 `Room.member_unit_ids`）。
        它**只用于取数**，不影响名单 —— 名单仍由 `roster`（中文名）决定。
        ★ 为什么必须有它：C# 收到名字后只能**全图按名扫**，重名时命中第一个，而它回填的
        `entry["name"]` 在重名时与查询串**逐字相同** ⇒ Python 与模型**根本无法察觉**
        拿到的是另一个人的境界/宗门/好感。有了 id 就走 `ResolveEx(name, id)` 的
        ②unitID精确 分支，零歧义。缺项无害：那一条回落按名，行为与本功能上线前一致。

        缺省 None = 单聊：C# 不必产出 `others`，Python 侧退化成改动前的行为。

        `npc_unit_id` = **说话者自己**的精确 unitID（"我是谁"）。C# 侧原先只能
        `Resolve(npc_id)` 按名解析 —— 而那正是真机事故的形态（用户的"自身部分内容也是错的，
        太离谱了"）：全图重名时自身段挂在另一个同名者身上，**不报错、不缺字段**。
        空串 = 未知 ⇒ 回落按名（与本功能上线前一致）。
        """
        ...

    def call_tool(self, name: str, arguments: Dict[str, Any], npc_id: Optional[str] = None) -> Dict[str, Any]:
        """执行工具。返回 {"success": bool, "data": Any, "error": str?}，data 将以 role:tool 回灌模型。

        `npc_id` = **发起这次工具调用的 NPC**（09-13 加）：C# 侧靠它把"动作完成"归属到具体 NPC
        （用于"同格动作完成 → 自动打开对话 UI"，见 ActionWatcher）。缺省 None = 不归属。
        """
        ...

    async def call_extension_tool(self, entry, arguments, npc_id=None, unit_id="", call_id=""):
        ...



# ---------- Stub：脱离游戏的内存桩 ----------
class StubGameBridge:
    """内存桩：自带最小世界，供 tests 脱离 Game.exe 跑通全链路"""

    # 需同处一地（面对面）才能执行的动作：world_ai_action 仅列出的 op（spar/attack/双修/传功）。
    # 对齐神识传音 §5.3：坐标不一致（异地传音）时此类行动不可用，应改以言语相商。
    _FACE_TO_FACE_OPS: Dict[str, Any] = {
        # combat_duel 已并入 world_ai_action：spar/attack 与 双修/传功 需同格，论道/邀约等言语往来可远程
        "world_ai_action": ("spar", "attack", "shuang_xiu", "chuan_gong"),
    }

    def __init__(self):
        # 每 NPC 一份极简档案：可按需 seed
        self._units: Dict[str, Dict[str, Any]] = {}
        self._world = {
            # sects 概览走 _query_world 的结构化默认值（对齐真机 C# QueryWorldSects 字段形态）
            "realms": ["炼气", "筑基", "结晶", "金丹", "具灵", "元婴", "化神", "悟道"],
        }

    # 默认可去地点表（places/travel 共用同一份，保证查询与传送口径一致）
    _DEFAULT_PLACES = [
        {"name": "白帝城", "cat": "城镇", "region": "永宁州", "point": {"x": 100, "y": 200}},
        {"name": "北斗剑宗", "cat": "宗门", "region": "永宁州", "point": {"x": 300, "y": 400}},
        {"name": "天机阁藏经洞", "cat": "突破材料", "region": "永宁州", "point": {"x": 150, "y": 260}},
        {"name": "器灵残骸", "cat": "器灵材料", "region": "雷泽", "point": {"x": 540, "y": 120}},
    ]

    def seed_unit(self, npc_id: str, profile: Dict[str, Any]):
        self._units[npc_id] = profile

    # -- L1 快照 --
    def get_context(self, npc_id: str, roster: Optional[List[str]] = None,
                    roster_ids: Optional[Dict[str, str]] = None,
                    npc_unit_id: str = "") -> Dict[str, Any]:
        """内存桩：`roster` / `roster_ids` / `npc_unit_id` 都只收下不使用 —— 桩的 `raw` 就是
        seed 进去的 profile 本体，测试直接 `bridge.seed_unit(npc, {..., "others": [...]})`
        注入同席明细即可（比让桩自己按 roster 造人更直观，也让测试能精确控制"谁解析不到"）。
        桩没有"按名解析"这一步，所以身份表对它没有意义 —— 留着形参只为签名与真桥一致。"""
        # 若无档案，给最小兜底；有档案则拼 200 字内快照
        p = self._units.get(npc_id, {})
        if not p:
            text = f"自身：{npc_id}（档案未预置，Stub 兜底）\n玩家：韩立 筑基 同格 关系：道友 好感120\n近况：无"
            return {"text": text, "raw": {"npc_id": npc_id, "stub": True}}
        realm = p.get("realm", "筑基")
        sect = p.get("sect", "无宗门")
        pos = p.get("pos", "永宁州")
        mood = p.get("mood", 70)
        power = p.get("power", 5000)
        player = p.get("player", {"name": "韩立", "realm": "筑基", "relation": "道友", "intim": 120, "same_grid": True})
        recent = p.get("recent", "上月与韩立切磋一次")
        same = "同格" if player.get("same_grid") else "异地"
        text = (
            f"自身：{npc_id} {realm} {sect} {pos} 心情{mood} 战力{power}\n"
            f"玩家：{player.get('name')} {player.get('realm')} {same} 关系：{player.get('relation')} 好感{player.get('intim')}\n"
            f"近况：{recent}"
        )
        return {"text": text, "raw": p}

    # -- 工具执行：按 8 工具分发，均为只读/内存写，无副作用外溢 --
    def call_tool(self, name: str, arguments: Dict[str, Any], npc_id: Optional[str] = None) -> Dict[str, Any]:
        # npc_id 只在真机（WsBridge）有意义：内存桩没有"哪个 NPC 在动手"这层归属
        try:
            if name == "inspect_unit":
                return self._inspect_unit(arguments)
            if name == "search_units":
                return self._search_units(arguments)
            if name == "query_world":
                return self._query_world(arguments)
            if name in ("social_relation", "movement", "world_ai_action", "economy_item", "item_acquire"):
                return self._action_stub(name, arguments)
            if name == "trade":
                return self._trade(arguments)
            return {"success": False, "error": f"unknown tool {name}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _inspect_unit(self, args: Dict[str, Any]) -> Dict[str, Any]:
        target = args.get("target", "")
        classes = args.get("classes") or ["brief"]
        if isinstance(classes, str):
            classes = [classes]
        page = int(args.get("log_page", 1))
        # 查档案
        p = self._units.get(target)
        if p is None:
            return {"success": False, "error": f"未找到 {target}，可先 search_units 搜索"}
        data: Dict[str, Any] = {"name": target}
        if "brief" in classes:
            # 气运随 brief（与真机 C# 契约同口径）：born/added 分列，后天气运动态变化
            luck = p.get("luck") or {}
            data.update({"realm": p.get("realm"), "sect": p.get("sect"),
                         "luck": {"born": luck.get("born", []), "added": luck.get("added", [])}})
            # 关系三项是**被查者 → 发起者**的相对量（与 C# InspectUnit 同口径，09-21）：
            # 档案里的 `player` 子字典 = 对玩家，`relations[名字]` = 对那个人。
            # 发起者缺 → 回落对玩家（老形状，不给 `ref`）；自查 → 三项都不给（自己对自己无意义）。
            init = str(args.get("initiator") or "")
            if init in ("", "玩家", "player"):
                view = p.get("player") or {}
                data.update({"relation": view.get("relation", "陌生"), "intim": view.get("intim")})
            elif init != target:
                view = (p.get("relations") or {}).get(init) or {}
                data.update({"relation": view.get("relation", "陌生"), "intim": view.get("intim"),
                             "same_grid": bool(view.get("same_grid", True)), "ref": init})
        if "stats" in classes:
            data.update({"mood": p.get("mood"), "power": p.get("power")})
        if "abilities" in classes:
            data.update({"abilities": p.get("abilities", [])})
        if "inventory" in classes:
            # 分类背包（与真机 C# 契约同口径）：props=[{cat, items:[{name,count,worth,total}...], misc}]
            # 11-10：mock 侧也支持 inventory_cat / inventory_find —— 否则本地跑起来
            # 「只看丹符」会返回空、与真机行为不一致，测试会给出假结论。
            raw_items = p.get("items", []) or []
            cat_filter = [str(x).strip() for x in (args.get("inventory_cat") or []) if str(x).strip()]
            find = str(args.get("inventory_find") or "").strip()
            if cat_filter and "其他" not in cat_filter:
                raw_items = []          # mock 里全部归「其他」，点名别的类即空
            if find:
                raw_items = [s for s in raw_items if find.lower() in str(s).lower()]
            props = [{"name": s, "count": 1, "worth": 0, "total": 0, "desc": ""} for s in raw_items]
            inv: Dict[str, Any] = {
                "props": ([{"cat": "其他", "items": props}] if props else []),
                "equips": [{"name": s, "worth": 0} for s in (p.get("equips", []) or [])],
            }
            if cat_filter:
                inv["cats"] = cat_filter
            if find:
                inv["find"] = find
            # ★ 必须挂在 `inventory` 名下 ★ —— 渲染层读的是 `data["inventory"]`（text_render:554），
            # 而本桩过去把 props/equips 平铺在 data 顶层：桩能跑、测试也绿，但**渲染出来永远是空背包**，
            # 「只看丹符」这类新功能在本地根本验证不了（真机 C# 就是嵌在 inventory 里的）。
            data["inventory"] = inv
        if "relationships" in classes:
            data.update({"relations": p.get("relations", {"player": p.get("player")})})
        if "logs" in classes:
            logs = p.get("logs", [])
            since = int(args.get("log_since_month", 0) or 0)
            until = int(args.get("log_until_month", 0) or 0)
            if since > 0 or until > 0:
                logs = [x for x in logs if isinstance(x, dict) and x.get("month")
                        and (since <= 0 or x["month"] >= since) and (until <= 0 or x["month"] <= until)]
            start = (page - 1) * 5
            items = logs[start : start + 5]
            data.update({"items": items, "page": page, "has_more": start + 5 < len(logs)})
        return {"success": True, "data": data}

    def _search_units(self, args: Dict[str, Any]) -> Dict[str, Any]:
        # 全局查询匹配：全图单位按 filters 字典（名字/关系/境界/宗门/地区/种族/性别）过滤，好感优先前 10
        filters = args.get("filters") or {}
        keyword = filters.get("keyword") or ""
        relation = filters.get("relation")
        realm = filters.get("realm")
        sect = filters.get("sect")
        region = filters.get("region")
        race = filters.get("race")
        sex = filters.get("sex")
        out = []
        for nid, p in self._units.items():
            rel = p.get("player", {}).get("relation")
            intim = p.get("player", {}).get("intim", 0)
            if relation:
                if relation == "好感":
                    pass  # 不加过滤，按好感排即可
                elif rel != relation:
                    continue
            if keyword and keyword not in nid and keyword not in str(p):
                continue
            if realm and realm not in (p.get("realm") or ""):
                continue
            if sect and sect not in (p.get("sect") or ""):
                continue
            if region and region not in (p.get("region") or ""):
                continue
            if race and race != p.get("race"):
                continue
            if sex and sex != p.get("sex"):
                continue
            out.append({"name": nid, "relation": rel or "陌生", "intim": intim, "realm": p.get("realm"), "sect": p.get("sect"), "region": p.get("region")})
        # 好感优先排序，取前 10
        try:
            out.sort(key=lambda x: x.get("intim", 0), reverse=True)
        except Exception:
            pass
        return {"success": True, "data": {"items": out[:10], "total": len(out)}}

    def _query_world(self, args: Dict[str, Any]) -> Dict[str, Any]:
        topic = args.get("topic", "sects")
        if topic == "sects":
            # 真机对应 C# QueryWorldSects（MapBuildSchool 名号组成/存亡被占/主宗-分宗层级/类型宗旨气运）
            sects = self._world.get("sects")
            if sects is None:
                sects = [
                    {"name": "北斗剑宗", "region": "永宁州", "point": {"x": 300, "y": 400},
                     "main_name": "北斗", "branch_name": "剑宗", "is_top": True, "is_hold": False,
                     "type": "剑修", "slogans": [{"slogan": "以剑入道，不问长生"}], "fate": "气运亨通",
                     "member_count": 42, "reputation": 860, "leader": "玄阳子"},
                    {"name": "化神殿", "region": "雷泽", "point": {"x": 520, "y": 90},
                     "main_name": "化神", "branch_name": "殿", "is_top": True, "is_hold": False,
                     "type": "魔道", "slogans": [{"slogan": "神魂至上"}], "fate": "气数衰微",
                     "member_count": 27, "reputation": 410, "enemy": "北斗剑宗"},
                    {"name": "七星阁", "region": "白源区", "point": {"x": 80, "y": 610},
                     "main_name": "七星", "branch_name": "阁", "is_top": True, "is_hold": False,
                     "type": "中立", "slogans": [{"slogan": "观星望气，不涉纷争"}], "fate": "气运平顺",
                     "member_count": 19, "reputation": 300},
                ]
            return {"success": True, "data": {"sects": sects, "total": len(sects)}}
        if topic == "region":
            return {"success": True, "data": {"areas": self._world.get("areas", ["白源区", "永宁州", "雷泽"])}}
        if topic == "events":
            # count 由模型决定（默认 12 条）；真机对应 C# QueryWorldEvents(args["count"])
            ev = list(self._world.get("events", []))
            n = max(1, min(120, int(args.get("count", 12) or 12)))
            ev = ev[:n]
            return {"success": True, "data": {"events": ev, "count": len(ev)}}
        if topic == "places":
            # 可去地点（cat 分类+区域+坐标）；真机对应 C# QueryWorldPlaces(region, cat)
            # cat 省略/全部=城镇+宗门（旧语义）；突破材料/器灵材料=建物+事件双链按小地图分类号采集
            cat = (args.get("cat") or "").strip()
            places = self._world.get("places") or StubGameBridge._DEFAULT_PLACES
            if cat and cat != "全部":
                places = [p for p in places if p.get("cat") == cat]
            return {"success": True, "data": {"places": places, "total": len(places),
                                              **({"cat": cat} if cat and cat != "全部" else {})}}
        if topic == "rankings":
            return self._rankings(args)
        return {"success": True, "data": self._world}

    def _rankings(self, args: Dict[str, Any]) -> Dict[str, Any]:
        # Stub：按预置档案指标排序；真机对应 C# QueryWorldRankings（全图扫描四榜）
        board = args.get("board", "power")
        top = int(args.get("top", 10))
        if top < 1:
            top = 1
        if top > 200:
            top = 200
        key = {"power": "power", "reputation": "reputation", "beauty": "beauty", "money": "money"}.get(board)
        if key is None:
            return {"success": False, "error": f"未知榜单 {board}，可选 power/reputation/beauty/money"}
        rows = []
        for nid, p in self._units.items():
            rows.append({
                "name": nid,
                "score": p.get(key, 0),
                "realm": p.get("realm"),
                "sect": p.get("sect"),
            })
        rows.sort(key=lambda x: x.get("score", 0), reverse=True)
        return {"success": True, "data": {"board": board, "items": rows[:top], "total": len(rows)}}

    # ---------- 动作的对手方（09-16：target 缺省 = 玩家） ----------

    @staticmethod
    def _counterparty(args: Dict[str, Any]) -> str:
        """动作对手方：返回空串 = 玩家（老行为，逐字节不变）；非空 = 那个 NPC 的真名。"""
        t = str(args.get("target") or "").strip()
        return "" if t in ("", "玩家", "player") else t

    @staticmethod
    def _rel_view(tgt: Dict[str, Any], other: str) -> Dict[str, Any]:
        """actor 视角下与对手方的关系视图（可写）。

        `other` 为空 → 与玩家的关系，沿用档案里的 `player` 子字典（老形状不变）；
        非空 → 走档案的 `relations[名字]`，没有就现造一个中性条目（同格/陌生/好感0）。
        未 seed 档案的 actor 拿到的是临时字典，写入不落库（与改动前一致）。
        """
        if not other:
            return tgt.get("player") or {}
        rels = tgt.get("relations")
        if isinstance(rels, dict) and isinstance(rels.get(other), dict):
            return rels[other]
        r = {"name": other, "relation": "陌生", "intim": 0, "same_grid": True}
        if isinstance(tgt, dict) and tgt:
            tgt.setdefault("relations", {})[other] = r
        return r

    @staticmethod
    def _bag_have(bag: List[Any], name: str) -> int:
        """扁平背包（形如 "灵石1000"/"丹药5"）里某物的持有数。"""
        have = 0
        for it in bag:
            if str(it).startswith(name):
                digits = "".join(ch for ch in str(it)[len(name):] if ch.isdigit())
                have += int(digits) if digits else 1
        return have

    @staticmethod
    def _bag_take(bag: List[Any], name: str, n: int) -> int:
        """取出 n 个（返回实际取出数）；栈清空即摘条目，有剩就改写数量。"""
        for it in list(bag):
            if not str(it).startswith(name):
                continue
            digits = "".join(ch for ch in str(it)[len(name):] if ch.isdigit())
            have = int(digits) if digits else 1
            take = min(have, n)
            bag.remove(it)
            if have - take > 0:
                bag.append(f"{name}{have - take}")
            return take
        return 0

    @staticmethod
    def _bag_add(bag: List[Any], name: str, n: int) -> None:
        for i, it in enumerate(list(bag)):
            if str(it).startswith(name):
                digits = "".join(ch for ch in str(it)[len(name):] if ch.isdigit())
                have = int(digits) if digits else 1
                bag[i] = f"{name}{have + n}"
                return
        bag.append(f"{name}{n}")

    def _action_stub(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        # actor 取 initiator；对手方缺省 = 玩家（老行为），填了 target 才是其他 NPC
        actor_name = args.get("initiator") or ""
        tgt = self._units.get(actor_name, {})
        other = self._counterparty(args)
        rel = self._rel_view(tgt, other)
        # 对手方缺省按同格处理（未 seed 的兜底不误伤）；有档案则按其真实 same_grid 判定
        same = True if not tgt else rel.get("same_grid", True)
        need = self._FACE_TO_FACE_OPS.get(name)
        op = args.get("op")
        blocked = need == "all" or (isinstance(need, tuple) and op in need)
        if blocked and not same:
            return {
                "success": False,
                "error": f"{name}({op}) 需与你同处一地才能进行，当前与你异地相隔（神识传音），无法当面实施",
            }
        # 对 NPC：这些动作没有对等物（原生窗/功法面板/战斗 UI 都是给玩家的）→ **显式拒绝**，
        # 绝不静默落回玩家（宁 Fail 不静默，见 schemas 里 target 的说明）。
        if other and name == "world_ai_action":
            return {"success": False,
                    "error": f"world_ai_action({op}) 的对象只能是玩家，暂不支持对 {other} 动手"}
        if name == "social_relation":
            return self._social_relation(args, tgt, rel, other)
        if name == "economy_item":
            return self._economy_item(args, tgt, rel, other)
        if name == "movement":
            return self._movement(args, tgt, rel, other)
        if name == "item_acquire":
            return self._item_acquire(args, tgt, rel, other)
        return {"success": True, "data": {"tool": name, "args": args, "stub": True}}

    def _item_acquire(self, args: Dict[str, Any], tgt: Dict[str, Any], rel: Dict[str, Any],
                      other: str) -> Dict[str, Any]:
        # 偷/讨，actor 恒为 initiator；对象缺省=玩家，填 target 才是其他 NPC（免窗直接转移）
        op = args.get("op", "")
        initiator = args.get("initiator") or ""
        item_name = args.get("item_name", "")
        count = max(1, int(args.get("count", 1)))
        cp = {"counterparty": other} if other else {}
        if op not in ("steal_item", "ask_for"):
            return {"success": False, "error": f"unsupported item_acquire op: {op}"}
        if not item_name:
            return {"success": False, "error": "缺少 item_name（道具中文名），可先 inspect_unit(classes=inventory)"}
        # 灵石：偷窃一律拒绝（原生 soleID 接口对货币无对等物）；**讨要两条路都通**
        # （09-17 提案制对 NPC；09-21 起对玩家也通 —— C# 复用纯灵石赠送同款自制确认窗，
        # 桩里没有玩家可点，按"窗已弹、等回应"给 pending，与道具对玩家同形）。与 C# 同口径。
        recv_tag = {"receiving": True} if args.get("accepting_gift") else {}
        if "灵石" in item_name and op != "ask_for":
            return {"success": False,
                    "error": f"「{item_name}」是货币不是道具，无法偷窃；灵石往来请用 economy_item（送出）"
                             f"或 ask_for（讨要、或收下玩家主动要送的）",
                    "data": {"item_name": item_name, "requested": count, **cp}}
        if op == "steal_item":
            # 官方 UnitActionRoleStealItem(toUnit, propsSoleID) 无数量参数，恒为整栈偷取——count 不参与（与真机 C# 端同口径）
            stack = 1
            if other:
                # 对 NPC：整栈数从**受害者**背包现算（玩家背包不在桩里建模，故老路径恒 1）
                victim = self._units.get(other, {})
                stack = self._bag_have(victim.get("items") or [], item_name)
                if stack <= 0:
                    return {"success": False,
                            "error": f"{other} 背包中没有「{item_name}」，可先 inspect_unit(classes=inventory) 确认",
                            "data": {"item_name": item_name, **cp}}
            return {"success": True, "data": {"op": op, "target": initiator, "item_name": item_name,
                                              "stack_count": stack, **cp}}
        # ask_for：对 NPC 免窗直接转移；对玩家仍是原生讨要（等玩家选择）
        if other:
            victim = self._units.get(other, {})
            bag = victim.get("items") if isinstance(victim.get("items"), list) else []
            have = self._bag_have(bag, item_name)
            if have < count:
                return {"success": False,
                        "error": f"{other} 的「{item_name}」仅 {have} 个，不足 {count} 个（讨要按单个栈计数，不支持跨栈合并）",
                        "data": {"item_name": item_name, "requested": count, "stack_count": have, **cp}}
            took = self._bag_take(bag, item_name, count)
            if isinstance(tgt.get("items"), list) and took:
                self._bag_add(tgt["items"], item_name, took)
            return {"success": True, "data": {"op": op, "target": initiator, "item_name": item_name,
                                              "count": count, "accepted": True, **cp}}
        return {"success": True, "data": {"op": op, "target": initiator, "item_name": item_name,
                                          "count": count, "pending": True, **recv_tag}}

    def _movement(self, args: Dict[str, Any], tgt: Dict[str, Any], rel: Dict[str, Any],
                  other: str) -> Dict[str, Any]:
        # 位移，actor=initiator；对手方缺省=玩家（summon/teleport 都是"与某人的相对位移"）
        op = args.get("op", "")
        initiator = args.get("initiator") or ""
        if op == "travel":
            # NPC 前往指定城镇/宗门；真机对应 C# ResolveBuild（名精确>包含，region 消歧）+ UnitActionMoveNPC(任意点)
            dest = (args.get("destination") or "").strip()
            region = (args.get("region") or "").strip()
            if not dest:
                return {"success": False, "error": "缺少 destination（可先 query_world topic=places 查看可去地点）"}
            places = self._world.get("places") or StubGameBridge._DEFAULT_PLACES
            hit = next((p for p in places if p.get("name") == dest and (not region or region in p.get("region", ""))), None)
            if places and hit is None:
                hit = next((p for p in places if dest in p.get("name", "") or p.get("name", "") in dest), None)
            if places and hit is None:
                return {"success": False, "error": f"未找到地点「{dest}」，可先 query_world topic=places 查看可去的城镇/宗门名"}
            where = dest + (f"（{region}）" if region else "")
            return {"success": True, "data": {"op": op, "target": initiator, "destination": dest,
                                              "region": region or (hit or {}).get("region", ""),
                                              "moved": True}}
        if op not in ("summon", "teleport"):
            return {"success": False, "error": f"unsupported movement op: {op}"}
        same = True if not tgt else rel.get("same_grid", True)
        cp = {"counterparty": other} if other else {}
        if same:
            return {"success": True, "data": {"op": op, "target": initiator, **cp}}
        return {"success": True, "data": {"op": op, "target": initiator, "moved": True, **cp}}

    def _economy_item(self, args: Dict[str, Any], tgt: Dict[str, Any], rel: Dict[str, Any],
                      other: str) -> Dict[str, Any]:
        # 赠送，actor=initiator；接收方缺省=玩家（老路径），填 target 才是其他 NPC（免窗直接交付）
        initiator = args.get("initiator") or ""
        via = args.get("via", "direct")
        items = args.get("items") or []
        # 兼容旧 item_name 单参
        if not items and args.get("item_name"):
            items = [{"item_name": args["item_name"], "count": int(args.get("count", 1))}]
        if not items:
            return {"success": False, "error": "缺少 items（[{item_name, count}, ...]），可先 inspect_unit(classes=inventory)"}

        bag = (tgt.get("items") or []) if tgt else []  # 形如 "灵石1000"/"丹药5"

        def bag_have(name: str) -> int:
            return self._bag_have(bag, name)

        results: List[Dict[str, Any]] = []
        money_total = 0
        props_gave = 0
        any_gave = False
        for it in items:
            item_name = it.get("item_name", "")
            count = max(1, int(it.get("count", 1)))
            if not item_name:
                continue
            if "灵石" in item_name:
                have = bag_have("灵石")
                actual = min(count, have)
                if actual <= 0:
                    results.append({"item": item_name, "requested": count, "actual": 0, "error": f"灵石不足（持有 {have}）"})
                else:
                    money_total += actual
                    any_gave = True
                    results.append({"item": item_name, "requested": count, "actual": actual, "mode": "money"})
            else:
                have = bag_have(item_name)
                actual = min(count, have)
                if actual <= 0:
                    results.append({"item": item_name, "requested": count, "actual": 0, "error": "背包中没有，可先 inspect_unit(classes=inventory)"})
                else:
                    props_gave += actual
                    any_gave = True
                    results.append({"item": item_name, "requested": count, "actual": actual, "mode": "props"})

        if not any_gave:
            return {"success": False, "error": "所有赠送项均未达成（详见 items.error）", "data": {"items": results}}

        # 对 NPC：免窗直写 —— 道具真从发起方移到接收方（玩家背包不在桩里建模，故老路径不变）
        if other and isinstance(tgt.get("items"), list):
            dst = self._units.get(other)
            dst_bag = dst.setdefault("items", []) if isinstance(dst, dict) else None
            for r in results:
                if r.get("actual") and not r.get("error"):
                    took = self._bag_take(tgt["items"], r["item"], int(r["actual"]))
                    if dst_bag is not None and took:
                        self._bag_add(dst_bag, r["item"], took)

        # 纯数据形态（对齐真机 C#）：叙述由 Python 润色层组装
        return {"success": True, "data": {"op": "give_item", "target": initiator, "items": results,
                                          "via": via, "accepted": True, "refused_count": 0,
                                          "same_grid": bool(tgt) and rel.get("same_grid", True),
                                          **({"counterparty": other} if other else {})}}

    def _trade(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """买卖（09-17）：真名解析双方 → 整笔校验 → 拆栈/入包 + 灵石结算。

        与 C# 同口径的最小实现：数量/价钱都**整笔满足**（不像赠送那样"有多少送多少"），
        且只在校验全过之后才动货与钱。count/price 的 default+钳制必须与 Python 闸门的
        `_trade_fields` 归一化对齐，否则"同条款回发 = 成交"的判定会与原条款漂移。
        """
        seller_name = str(args.get("seller") or "").strip()
        buyer_name = str(args.get("buyer") or "").strip()
        item = str(args.get("item") or "").strip()
        try:
            count = max(1, int(args.get("count", 1)))
        except Exception:
            count = 1
        try:
            price = max(0, int(args.get("price", 0)))
        except Exception:
            price = 0
        if not seller_name or not buyer_name:
            return {"success": False, "error": "trade 需要 seller（卖方）与 buyer（买方）"}
        if not item:
            return {"success": False, "error": "trade 需要 item（道具中文名）"}
        if "灵石" in item:
            return {"success": False,
                    "error": "灵石是货币不是商品：item 只能填背包道具；单纯给灵石请用 economy_item"}
        if seller_name == buyer_name:
            return {"success": False, "error": f"卖方与买方是同一人（{seller_name}），无法与自己交易"}
        seller = self._units.get(seller_name)
        buyer = self._units.get(buyer_name)
        if seller is None:
            return {"success": False, "error": "未找到卖方 " + seller_name}
        if buyer is None:
            return {"success": False, "error": "未找到买方 " + buyer_name}
        seller_bag = seller.get("items")
        if not isinstance(seller_bag, list):
            seller_bag = seller["items"] = []
        buyer_bag = buyer.get("items")
        if not isinstance(buyer_bag, list):
            buyer_bag = buyer["items"] = []
        have = self._bag_have(seller_bag, item)
        if have < count:
            return {"success": False,
                    "error": f"卖方 {seller_name} 只有「{item}」×{have}，不够 ×{count}；买卖必须整笔满足"}
        if price > 0:
            money = self._bag_have(buyer_bag, "灵石")
            if money < price:
                return {"success": False,
                        "error": f"买方 {buyer_name} 灵石不足（持有 {money}，需付 {price}）"}
        # 校验全过才落刀：拆栈 → 入包 → 灵石（桩无需回滚，顺序与 C# 的"货先钱后"一致）
        took = self._bag_take(seller_bag, item, count)
        if took:
            self._bag_add(buyer_bag, item, took)
        if price > 0:
            self._bag_take(buyer_bag, "灵石", price)
            self._bag_add(seller_bag, "灵石", price)
        return {"success": True, "data": {"op": "trade", "seller": seller_name, "buyer": buyer_name,
                                          "item": item, "count": count, "price": price,
                                          "item_moved": True, "same_grid": True}}

    def _social_relation(self, args: Dict[str, Any], tgt: Dict[str, Any], rel: Dict[str, Any],
                         other: str) -> Dict[str, Any]:
        # 关系动作，actor=initiator；对象缺省=玩家（老路径），填 target 才是其他 NPC（免窗直接生效）
        op = args.get("op", "")
        initiator = args.get("initiator") or ""
        who = other or initiator          # 文案里的"对面那个人"：对玩家时沿用旧措辞（= actor 名）
        cp = {"counterparty": other} if other else {}
        intim = rel.get("intim", 0)
        cur = rel.get("relation", "陌生")

        if op == "chuan_hua":
            # 捎话（11-12）：与 C# 同一套分工 —— **这里只解析收信人、把台词原样带回**，
            # 真正的投递在 Python 侧（`agent/mailbox.deliver`：账本是 Python 的物件）。
            # stub 照这个分工实现，否则离线/单测路径会"看起来送到了"而其实谁也没收到。
            words = str(args.get("message") or "").strip()
            if not words:
                return {"success": False, "error": "捎话要写清捎什么（message 是空的）。"}
            if not other:
                return {"success": False, "error": "捎话的对象要是另一个 NPC（target 填他的真名）"}
            return {"success": True, "data": {"op": op, "target": initiator,
                                              "message": words, **cp}}

        if op in ("add_intim", "reduce_intim"):
            # 量级与 C# 对齐（11-12）：`IntimStepMax = 120`、缺省 `IntimStepDefault = 15`。
            # 原先这里是 min(10, …) / 缺省 5 —— 那是 10-12 **放宽之前**的老刻度，
            # 于是离线/单测路径永远只能动 10 点，而真机可以动 120。
            # 症状很隐蔽：测试全绿、感觉"能加好感"，但**量级差一个数量级**。
            # 负向不封底（仇怨是游戏内既有的负值域），与 C# 同口径。
            delta = max(1, min(120, int(args.get("value", 15))))
            rel["intim"] = intim + delta if op == "add_intim" else intim - delta
            return {"success": True, "data": {"op": op, "target": initiator, "requested": delta,
                                              "actual_delta": delta, "intim_before": intim,
                                              "current_intim": rel["intim"], **cp}}

        # 建立关系状态机：op -> (前置关系, 好感门槛, 成功后关系)
        establish = {
            "jie_yuan": (None, 180, "道侣"),
            "marry": ("道侣", None, "夫妻"),
            "bai_shi": (None, None, "师徒"),
            "shou_tu": (None, None, "师徒"),
            "ren_yi_fu_mu": (None, None, "义父母"),
            "jie_yi": (None, None, "结义"),
        }
        if op in establish:
            need, intim_th, after = establish[op]
            if cur == after:
                return {"success": False, "error": f"与{who}已是{after}，无需重复建立"}
            if need and cur != need:
                return {"success": False, "error": f"需先与{who}{need}，当前{cur}"}
            if intim_th and intim < intim_th:
                return {"success": False, "error": f"与{who}好感不足，需≥{intim_th}，当前{intim}",
                        "current_intim": intim, **cp}
            rel["relation"] = after
            return {"success": True, "data": {"op": op, "target": initiator, "relation": after, **cp}}

        # 解除关系状态机：op -> (前置关系, 解除后关系)
        break_ops = {
            "jie_chu_jie_yuan": ("道侣", "前道侣"),
            "divorce": ("夫妻", "前夫妻"),
            "jie_chu_bai_shi": ("师徒", "前师徒"),
            "jie_chu_shou_tu": ("师徒", "前师徒"),
            "jie_chu_jie_yi": ("结义", "前结义"),
            "jie_chu_ren_yi_fu_mu": ("义父母", "前义父母"),
        }
        if op in break_ops:
            need, after = break_ops[op]
            if cur != need:
                return {"success": False, "error": f"与{who}并非{need}，当前{cur}"}
            rel["relation"] = after
            return {"success": True, "data": {"op": op, "target": initiator, "relation": after, **cp}}

        return {"success": False, "error": f"unknown social_relation op: {op}"}


# ---------- Ws：真机单 WebSocket 全双工 ----------
class WsGameBridge:
    """真机桥：经 WsServer 单连接与 C# 全双工互通（替代 HttpGameBridge）。

    GameBridge 协议不变：get_context / call_tool。C# 未连接/失败 → 兜底文本，
    保证对话不断（对齐原 HttpGameBridge 的容错语义）。
    """

    def __init__(self, ws: Any):
        self.ws = ws

    async def get_context(self, npc_id: str, roster: Optional[List[str]] = None,
                          roster_ids: Optional[Dict[str, str]] = None,
                          npc_unit_id: str = "") -> Dict[str, Any]:
        params: Dict[str, Any] = {"npc_id": npc_id}
        # 说话者自己的精确身份（"我是谁"）：非空才上行 —— 单聊/未知时载荷与改动前一致。
        if npc_unit_id:
            params["npc_unit_id"] = str(npc_unit_id)
        # roster 只在非空时上行：单聊不发这个键 —— 老 DLL（不认识它）拿到未知键也只是
        # 忽略，但**显式不发**能让"单聊"与"群聊"在抓包/日志里一眼可分，也免去 C# 判空。
        if roster:
            params["roster"] = list(roster)
            # 精确身份**只在有名单时才发**（没有名单就没有"同席者"可言）。
            # 与 roster 同一次上行：分开送会出现"名单是新的、身份是上一轮的"，
            # 而那一回合的同席段会挂到**别人**身上、名字看着却完全正常。
            ids = {str(k): str(v) for k, v in (roster_ids or {}).items()
                   if str(k).strip() and str(v or "").strip()}
            if ids:
                params["roster_ids"] = ids
        res = await self.ws.request("get_context", params)
        if isinstance(res, dict) and res.get("success"):
            data = res.get("data") or {}
            raw = data.get("raw") or {}
            if not raw:
                # 桥通但快照为空：模型将看不到人物状态（不是错误，但会让回答"变哑"）
                log.warning("L1 快照为空（npc=%s）：模型本回合看不到气运/好感/心情", npc_id)
            return {
                "text": data.get("text") or f"自身：{npc_id}（无快照）",
                "raw": raw,
            }
        err = res.get("error") if isinstance(res, dict) else "unknown"
        log.warning("L1 快照获取失败（npc=%s）：%s —— 本回合按无快照继续", npc_id, err)
        return {
            "text": f"自身：{npc_id}（桥未连接/取快照失败）",
            "raw": {"error": err},
        }

    async def call_tool(self, name: str, arguments: Dict[str, Any], npc_id: Optional[str] = None) -> Dict[str, Any]:
        """`npc_id` 随帧带上（09-13）：C# 用它判"这次动作属于哪个 NPC"——同格动作完成时自动开窗。"""
        return await self.ws.request("call_tool", {"name": name, "arguments": arguments, "npc_id": npc_id})


    async def call_extension_tool(self, entry, arguments, npc_id=None, unit_id="", call_id=""):
        import asyncio
        params = {"name": entry["schema"]["function"]["name"],
                  "registration": entry["registration"], "call_id": call_id,
                  "arguments": arguments, "npc_id": npc_id, "unit_id": unit_id}
        try:
            return await self.ws.request("call_extension_tool", params,
                                         timeout=entry["timeout_ms"] / 1000 + 5)
        except asyncio.CancelledError:
            # 只撤销尚未完成的调用，不把已经提交的游戏效果重跑一遍。
            await asyncio.shield(self.ws.request("extension_tool_cancel", {
                "call_id": call_id, "registration": entry["registration"], "unit_id": unit_id}, timeout=2))
            raise


# ---------- 路由桥：本地执行器优先，其余透传内层桥 ----------
class RoutingGameBridge:
    """实现 GameBridge 协议：工具 spec 声明了本地 executor 就直接执行（纯 Python/组合工具，
    无需 C#）；否则透传内层桥（真机 WsGameBridge / 脱机 StubGameBridge）。

    分层分权不变：DialogueAgent 只认 GameBridge 接口，不知道路由的存在。
    内置 10 工具都没有 executor ⇒ 一律透传，行为与改造前逐字一致。
    """

    def __init__(self, inner: Any):
        self.inner = inner

    def get_context(self, npc_id: str, roster: Optional[List[str]] = None,
                    roster_ids: Optional[Dict[str, str]] = None,
                    npc_unit_id: str = "") -> Any:
        return self.inner.get_context(npc_id, roster=roster, roster_ids=roster_ids,
                                      npc_unit_id=npc_unit_id)

    async def call_extension_tool(self, entry, arguments, npc_id=None, unit_id="", call_id=""):
        return await self.inner.call_extension_tool(
            entry, arguments, npc_id=npc_id, unit_id=unit_id, call_id=call_id)

    async def call_tool(self, name: str, arguments: Dict[str, Any], npc_id: Optional[str] = None) -> Dict[str, Any]:
        from ..tools.registry import REGISTRY
        executor = REGISTRY.executor(name)
        if executor is not None:
            ctx = {"npc_id": npc_id, "bridge": self.inner}
            try:
                res = executor(ctx, arguments)
                if asyncio.iscoroutine(res):
                    res = await res
                return res if isinstance(res, dict) else {"success": True, "data": res}
            except Exception as e:
                log.warning("工具 %s 本地执行异常：%s", name, e, exc_info=True)
                return {"success": False, "error": str(e)}
        res = self.inner.call_tool(name, arguments, npc_id=npc_id)
        if asyncio.iscoroutine(res):
            res = await res
        return res
