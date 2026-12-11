# 通讯录分类名录（筛选 / 自建 / 导入 / AI 感知）

> 现状页。设计拍板过程见 [journal/2026-12-10-通讯录分类筛选](../journal/2026-12-10-通讯录分类筛选/README.md)。

## 是什么

通讯录好友页 Tab 下方一条**分类筛选胶囊条**：全部 / 好友 / 道侣 / 亲人 / 结义 /
师傅 / 徒弟 / 仇人 / 玩家自建分类… / ＋新建。选中某分类后列表 = 该名录的成员，
行内 ✕ = 移出本名录；操作位提供「导入游戏关系」（内置）「＋加人」「删除分类」（自建，两段确认）。

**没有"情人"分类**（12-11 重扒反编定案）：游戏自己的关系匹配把 `Lover`（情人）与 `Married`
一并算"道侣"（`decomp_tool_dump.txt`：`relCn=="道侣" || relCn=="情人"`），亲族树上情人关系
就标在「道侣」框下——单列"情人"是造一个游戏 UI 里不存在的分组，玩家按树对不上。

**「好友」胶囊 = 实时派生的正向关系合集**（12-11 用户拍板"这个里面包括各种关系"）：
手动添加 ∪ 正式关系（道侣/亲人/结义/师傅/徒弟）∪ 正好感（游戏好友簿的人）——与游戏
「人际关系」树的「好友」框同语义。它**不落 categories.json**、没有导入/删人操作（✕ 走
通用语义）；「仇人」则相反，是负好感合集但**可管理**（导入/增删/AI 感知都在）。

## 数据真相与链路

- 真相在 Python `<存档目录>/categories.json`（`ContactsService`，与 contacts/hidden/known
  同一套原子写 + 未定档闸 + 按 world_root 分档）。一条分类 = 成员表 + **墓碑表**（removed）。
- C# 镜像在 `ContactStore`（`SetCategories` 整体替换 + 四个 Local* 乐观翻转），
  RPC 在 `ContactDuty.RequestCategories / ToggleCategory / AddCategoryMembers /
  RemoveCategoryMember / ImportCategory`；进世界/重连/补发身份三处与手动名单同刻重拉。
- 判据核 `ContactCategoryCore.cs`（零 Unity）：关系中文→内置分类映射（负好感即仇，
  与 `SubOf` 同源）、导入三分、名字校验；单测 `csharp/tests/ContactCategoryCoreTests`。
- 内置分类名单是**跨语言契约**：Python `BUILTIN_CATEGORIES` 与 C# `BuiltinNames`
  逐字同序，由 `tests/test_contact_categories_ui_contract.py` 钉住。

## 墓碑与导入（12-10 用户拍板）

「导入游戏关系」把此刻关系层里属于该分类的人并进名录，三分：

| 情形 | 行为 |
|---|---|
| 从未被玩家操作过 | **静默拉入**（source=import） |
| 已是成员 | 跳过（补空 unit_id） |
| 玩家曾手动删过（有墓碑） | **绝不静默复活** → 进侧边栏逐个/批量勾选确认 |

第二次调用带 `confirm` 名单（与同一批 candidates 一起），批准者拉入并销墓碑。
任何路径重新加入 = 销墓碑。侧边栏是运行时新建的覆盖卡（旧 `.ab` 可用，路线同「临时」Tab）。

## 分类视图的三条特判

1. **✕ 语义切换**：选中分类时 ✕ = 移出本名录（不动游戏关系、不删好友、不写 hidden.json）；
   「全部/好友」视图仍是原语义（删好友/隐藏）。
2. **隐藏过滤不套**：名录成员是玩家显式放进来的，"当年隐藏"挡不住"今天他自己进名录"。
3. **死者不进候选**：＋加人的候选排除已故（同建群口径）；已在名录的人从候选摘掉。

## AI 感知

`categories.json` 同时是模型上下文的数据源：`DialogueAgent._pre_step` 经装配层 provider
（`server.py` 挂 `loop.contact_tags = contacts.categories_of`）给 L1 raw 写 `player_tags`，
`SystemPrompt` 成「玩家名录」差分段（空 = 不发；进出名录那一刻文本变化天然通知模型）。
玩家说"去给仇人赔罪"时，NPC 侧模型知道"我被列进了仇人名录"。

## 复位纪律

分类筛选只在好友页有意义：切 Tab / 关面板 / 开搜索一律复位 `_catFilter`
（与 `_search`/`_pick` 同一套"下次打开从干净状态开始"契约）；换存档整表作废（`ResetForWorld`）。
