# 通讯录分类筛选 + 玩家自建分类（2026-12-10）

## 需求（用户口述）

通讯录在「好友/最近/临时/群聊」之外要更细的分类：道侣、妻子（游戏内=道侣）、亲人、师傅等；
加分类筛选；再加**玩家自建分类**（如"仇人名录"）；玩家可对每个分类里的人物增删。

用户拍板（AskUserQuestion 三问）：
1. 筛选位置：**好友页下方筛选条**（不做新 Tab——300px 轨道塞不下）。
2. 自动分类的增删权：**交给玩家**。分类成员是玩家管理的名单；内置分类提供
   「导入游戏关系」按钮。导入时**从未被玩家操作过的人静默拉入**；
   **曾被玩家删过（墓碑）的人**弹出侧边栏，逐个或批量确认后才拉入。
3. AI 可见性：**要**。分类并进 NPC 上下文注入（差分段），玩家说"去给仇人赔罪"时 AI 知道谁在名录里。

## 设计

### 分类集合

内置（名字即键，中文，与 `UnitSnapshot.RelationCn` 对齐）：

| 分类 | 游戏关系来源 |
|---|---|
| 道侣 | Married |
| 情人 | Lover |
| 亲人 | Parent/Children/ChildrenPrivate/ParentBack/ChildrenBack/Brother |
| 结义 | BrotherBack |
| 师傅 | Master |
| 徒弟 | Student |
| 仇人 | 仇人簿 / GetIntim<0 |

筛选条另有「全部」「好友」（=手动层 contacts.json，派生过滤，不进 categories.json）。
自建分类：任意名（≤12 字、不与内置/现有重名），成员完全由玩家增删或导入式管理。

### 持久层（Python `categories.json`，按存档 world_root 分目录）

```json
{"version":1,"categories":[
  {"name":"仇人名录","builtin":false,"created_at":1700000000,
   "members":[{"npc_id":"X","unit_id":"y","source":"manual|import","added_at":1700000000}],
   "removed":[{"npc_id":"Z","removed_at":1700000000}]}
]}
```

- `removed` 是**墓碑**：玩家从分类里删过谁。导入时命中墓碑 → 不静默拉回，进侧边栏待确认。
- 内置分类**读时合成**（盘上没有也要返回空条目），首次有成员/墓碑才落盘。
- 与 contacts/hidden/known/interactions 同款：原子写、坏文件空表兜底、未定档拒答（world_known）。

### RPC（ws_channel → ContactsService）

`list_categories` / `create_category` / `delete_category`（内置拒绝）/
`add_category_members`（批量，选人模式确认用）/ `remove_category_member`（写墓碑）/
`import_category_members` {name, candidates, confirm} → {added, need_confirm, skipped}。
confirm 非空 = 侧边栏玩家批准后的第二次调用（批准者清墓碑）。

### C# 侧

- `ContactCategoryCore.cs`（**判据核**，零 Unity 依赖）：关系→内置分类映射、导入三分
  （add/need_confirm/skip）、分类名校验。单测工程 `csharp/tests/ContactCategoryCoreTests`。
- `ContactStore`：分类镜像（顺序 + 成员 + 墓碑），`_categoriesLoaded`，`ResetForWorld` 一并清。
- `ContactDuty`：`RequestCategories` + 各写 RPC（本地镜像即时翻转、回包重拉校准，
  与 hidden/manual 同一套世界闸）。挂进 ModMain 三处重拉点 + `Show()`。
- `ContactPresenter`：
  - 筛选条：运行时新建横向滚动胶囊行（同「临时」Tab 路线，旧 `.ab` 可用），
    列表顶距 104→136 让位；仅好友页、非选择模式、非搜索时显示。
  - 分类视图行内 ✕ = **移出该分类**（两段确认，复用 `_unfriendArm*` 范式）；
    「全部/好友」视图 ✕ 语义不变（删好友/隐藏）。
  - 操作胶囊（选中分类时出现在筛选条尾部）：「导入游戏关系」（内置）「＋加人」「删除分类」（自建，两段确认）。
  - ＋加人 = 新 `PickMode.CategoryAdd`（复用 SelectBar/复选框/全选/取消；候选=好友页−已有成员，剔死者）。
  - 导入确认侧边栏：覆盖列表区的运行时卡片，逐行勾选 + 全选 + 「确认拉入」/「取消」。
  - ＋新建分类：筛选条上就地换出输入框 + 确认/取消（复用 InputField 工厂路线）。

### AI 注入

- `ContactsService.categories_of(npc_id)` → 分类名列表。
- 装配层把 provider 挂到 `AgentLoop`；`DialogueAgent._pre_step` 拿到 raw 后写
  `raw["player_tags"]`；`SystemPrompt` 新增差分段 `player_tags`（标签「玩家名录」）。
  段差分机制天然处理"进/出名录"的通知（与「近况」同一套）。

## 不做 / 下一步

- 分类改名（先删后建可替）；群聊页不参与筛选；「临时/最近」页不加筛选条。
- 自建分类对 `npc_initiative` 候选/冷却的影响：本期不动行为层，只做上下文感知。
- 给模型的查询工具（"名录里都有谁"）：上下文段已覆盖"这个人属于哪个名录"，
  全名录查询留作后续接口层工具。

## 验证计划

- Python：`tests/test_categories_store.py` + `tests/test_categories_rpc.py` + 段注入契约。
- C#：`ContactCategoryCoreTests`（映射/三分/校验）+ UI 契约断言（接线字面钉死）。
- 实机：开面板点筛选、建分类、加/删人、导入（含墓碑侧边栏）、AI 侧看 agent_loop.log
  出现「玩家名录」段。**没跑到的写进未验证。**

## 实施记录（当日）

| 层 | 落点 | 结果 |
|---|---|---|
| Python 存储 | `storage/contacts_store.py`（CATEGORIES_FILE + 六方法 + `_clean_category_name`） | store 12 项绿 |
| Python RPC | `transport/ws_channel.py` 六路由 | rpc 2 项绿 |
| AI 注入 | `dialogue_agent._pre_step` 写 `raw["player_tags"]`；`system_prompt` 新段「玩家名录」（order 1046）；`agent_loop`/`server.py` 挂 provider | 契约 5 项绿（含端到端进账本） |
| C# 判据核 | `csharp/contacts/ContactCategoryCore.cs` + 单测工程 | 33 断言绿 |
| C# 镜像/RPC | `ContactStore`（CategoryRec + Set/Local* + ResetForWorld 清表）、`ContactDuty`（五组 RPC 全带世界闸）、`ModMain` 三处重拉点 | 编译 0 警 0 错 |
| C# UI | `ContactUiBuilder`（FilterBar/Chip/ImportPanel/Row 工厂）+ `ContactPresenter`（`_catFilter`、`PickMode.CatAdd`、OnRemoveRow 分类支、导入乐观三分+回包覆盖） | 接线契约 5 项绿 |
| 既有护栏更新 | `test_dead_contacts_contract`（CatAdd 入排除行）、`test_l1_multi_npc` / `test_player_related_log_contract`（段清单加 player_tags） | 全绿 |
| 变异验证 | 删 RequestCategories 接线 / 删 ConfirmPick 的 CatAdd 分派 / 还原无条件 ExcludeHidden / 内置名"师傅→师父" | 4/4 变红，还原后绿 |
| 构建部署 | DLL `d48e3c21004d380e117c2124a55b4223` / exe `eb753e1267268acc4352adb3af2b4c67` 进 ModExportData（备份 .bak_1210_2131） | RC=0 |

环境差异（与代码无关）：本机无 F:\mod 编辑器工程（两处编辑器拷贝未同步）；
本机缺 openpyxl → `test_team_tool_contract` 两条读配表用例 ModuleNotFound。

## 未验证（需实机）

- 筛选条显示时列表顶距 104→138 的让位观感（AB 预制件与代码版是否同一几何）。
- ＋新建就地输入层的打字焦点；导入侧边栏在成员多时的滚动。
- 分类视图 ✕ 的两段确认与「好友」视图 ✕ 的语义切换是否清晰。
- AI 回合里「玩家名录」段的实际出现与措辞（看 `agent_loop.log`）。

## 实机三轮定案（12-11，详见 [archive/2026-12-11-通讯录分类实机修复](../../archive/2026-12-11-通讯录分类实机修复.md)）

1. 运行时新建的 ScrollRect+RectMask2D 在本游戏**不渲染**（诊断数据齐全）→ 全部改手动摆位；
2. `Object.Destroy` 帧末生效 → 同帧重渲叠影 → **胶囊池复用**根治；
3. 游戏语义 Lover=道侣（反编 `relCn=="道侣"||relCn=="情人"`）→ 内置分类删"情人"，六类制；
4. 面板运行时放大 500×800（用户授权），字号 14，一行十胶囊。

仍未实机：＋新建输入层打字焦点、导入侧边栏勾选确认全流程、AI「玩家名录」段出现。
