# 2026-12-12 · 通讯录关系人称 / 死亡误判 / 临时页加载中

分支：`fix/contact-relation-and-dead-gate`

## 用户报的五件事

1. 我是某 NPC 的师父，通讯录里他那一行写的是「师傅」——**人称反了**，应该是「徒弟」。其余关系同理。
2. 某个 NPC **没死**，但对话里提示「也许是已经遭遇了不测」——死亡判定误命中。
3. 通讯录「临时」页一直显示「临时传音记录加载中…」，一条都不显示。
4. 加了好友、在通讯录里有显示的 NPC，**死了之后就从通讯录里消失**——这正常吗？（不正常，见下）
5. 与 NPC 结成师徒后，对话追加的「玩家」段写「你与他结着师傅之谊」，**没说清谁是师傅谁是徒弟**，会误导模型。

## 证据（真机 Player.log，2026-12-12 18:08 那局）

```
610  world_hello 已发送 … world=                       ← 主菜单，尚无身份
622  [ContactDuty] Python 尚未取得存档身份 → 本次名单/索引回包为「拒绝回答」
948  IntoWorld 处理器第 1 次进入
952  load_happened 已发送 … world=BOlQu6                ← 身份已读到并宣告
1012 [ContactDuty] 丢弃跨档回包：它属于 (未知)，而本机当前世界是 (未确认) —— 不写镜像
1571 [ContactDuty] 通讯录快照同步：2 条 → 新增 0 / 更新 0 / 共 2
```

第 1012 行是**整局的分水岭**：进世界之后所有通讯录回包（`list_contacts` / `list_sessions` /
`list_hidden` / `list_known_contacts`）都被判废，一个字节都没写进镜像。

### 根因：进世界时「先宣告身份、后作废基准」

`ModMain.OnIntoWorldEvent` 的顺序是

```
FillWorldIdentity(p, true, true)   → ContactDuty.ExpectWorld("BOlQu6")   ← 宣告基准
SendWorldFrame("load_happened", p)
…
ContactDuty.ResetForWorld()        → _expectedWorld = ""                ← ★把刚宣告的基准抹掉
ContactDuty.RequestManualContacts(); RequestSessions(); RequestHidden(); RequestKnownContacts();
```

`ContactDuty.WorldMatches` 对空基准是 **fail-closed**（`_expectedWorld.Length == 0 → false`），
于是这四条重拉的回包全部落进 `NoteStaleReply()`。而 `NoteStaleReply` 只在
`_mirrorWorld != _expectedWorld` 时才标注 `WorldUnknown`——此刻两者都是空串，**相等**，
所以连「⚠ 尚未取得存档身份」的提示都不会出，面板只是安静地显示「加载中」。

这一条同时解释了两个现象：

- **临时页永远「加载中」**：`ContactStore.HeardLoaded` 只在 `list_sessions` 的有效回包里置真，
  回包被丢弃 ⇒ 永远是 false；而 `WorldUnknown` 又是 false ⇒ 状态条连警示都不显示。
- **加好友的 NPC 死后消失**：手动名单镜像与关系层快照（`known.json` 读侧）都没拉到，
  列表只剩「关系层现取」这一路；而死者 `GetUnit(id)` 恒 null、`GetIntimUnitData(false,false)`
  也不含死者 ⇒ 人一死就整条消失（`MergeDeadIntoContacts` 因 `KnownLoaded == false` 直接 return）。

**回答用户第 4 问：不正常。** 设计上死者必须留在通讯录（10-27「已故」层：行留着、标「已故」、
沉底、仍可点开翻旧账），本次是因为上面的身份基准被抹掉，快照读侧整局没工作。

## 其余三件的定位

### 关系人称反了（通讯录行）

`ContactPresenter.SubOf` 读的是 **NPC 自己的关系簿**：`ud.relationData.GetRelation(player)`。
引擎口径（`RelationTool` 的 `bai_shi` / `shou_tu` 注释 + 神识传音反编 `IsRelation(unit, 9)`）
是「**对方是我的什么**」——NPC 的簿子里 `Master` = 玩家是 NPC 的师傅。行副标题把它原样
`RelationCn` 成「师傅」贴在这位 NPC 的行上，于是人称反了。

`RelationNetwork.ToContactSnapshot`（`known.json` 的 `relation` 字段）存的也是同一口径，
所以已故行同样反了。**修法在渲染侧统一取反**（不在存储侧改，否则老快照里的已故行改不对）。

### 死亡误判

`UnitSnapshot.FindDead` 在「ID 没命中账本」时**按名遍历整个死亡账本**；而 `ChatPresenter`
的收件人判定拿的 `UnitIdRegistry.IdOf(npc)` 常常是空（按名开窗 / 关系层按名解析的人从不登记）。
于是**只要世上有一个同名死者，活着的同名 NPC 就被判成已故**——本工程早就写明「重名是常态」。

**用户复报：实际上不存在同名。** 那就只剩一种可能：**账本里确有他的记录，但他此刻还活着**。
账本不是"此刻世界的真相"，它是**存档数据**里的一份死亡档案：

- 写入点只有一个：引擎 `WorldUnitBase.Die()` → `DataUnitDie.UnitDie.AddUnitDie(this)`
  （反编实锤，见 `docs/archive/2026-10-19-队友重伤与死亡链路.md` §三）。它记的是"**发生过**一次死亡"，
  不是"**现在**不在世上"；
- 读出侧 `g.data.unitDie.allUnitDie`（兜底 `g.data.dataUnitDie`）与当前世界容器 `g.world.unit`
  是两套数据，**没有任何一处保证它们同步**；
- 收件闸拿的 id 来自 `UnitIdRegistry`（名字→ID 的**历史**登记，按存档隔离但仍可能陈旧），
  登记表给的 id 若不是他本人，按 id 查账本命中的就是**别人**。

⇒ 判据从「账本命中即死」收紧为「**世上还找得到这个人（按 id 或按名）就绝不判死**」：

```
① 按 id 解析得到活体        → 活（账本不看）
② 按名扫到活人              → 活（账本不看）   ← 复报后补上：原来只挡"按名兜底"那一条
③ 精确 id 命中死亡账本      → 死
④ 账本里有这个名字          → 死
```

代价写清楚：真死者若有个活着的同名者，会被当成活人（宁可少报一次死亡，不可把活人说死）。
另加**判死证据日志**（哪条路命中、账本 id / 账本名），下次再出现能直接定位，不再靠猜。

### 师徒方向没写清（L1 玩家段）

`raw.relations.player.relation` 同样是 NPC 关系簿口径（「玩家是我的什么」），
`SystemPrompt._relation_phrase` 把它套进 `你与{ta}结着{r}之谊` ⇒ 「你与他结着师傅之谊」，
模型读不出谁是师傅谁是徒弟。

## 修法（按文件）

| 文件 | 改什么 |
|---|---|
| `csharp/app/ModMain.cs` | 进世界：先 `ContactDuty.ResetForWorld()` 再 `FillWorldIdentity`（基准不再被抹掉） |
| `csharp/game/RelationLabelCore.cs`（新，纯核） | NPC 簿口径中文 → 玩家视角中文（师傅↔徒弟、父母↔子女、义父母↔义子女…） |
| `csharp/UI/ContactPresenter.cs` | 行副标题（活人 + 已故）过一遍 `RelationLabelCore` |
| `csharp/game/DeadJudgeCore.cs`（新，纯核） | 四个布尔的判定：活人优先于账本（按 id **或**按名都算活人） |
| `csharp/game/UnitSnapshot.cs` | `IsDead` 改成「按 id / 按名只要还找得到活人 ⇒ 绝不判死；世界里确实没有他，账本命中才作数」；判死留一行证据日志 |
| `agent/system_prompt.py` | `_relation_phrase` 对有方向的关系写明「{ta}是你的师傅/徒弟/…」 |

## 验证到哪 / 没验证的

**已验证**

- C# 纯核单测：`RelationLabelCoreTests`（22 断言）、`DeadJudgeCoreTests`（26 断言，含 16 种布尔组合穷举）全绿。
- Python 契约 `tests/test_contact_relation_direction_contract.py` 13 项全绿；
  **变异验证 8/8 捕获**（活人行/已故行不翻面、id 查询带按名兜底、拿掉按 id 活体闸、拿掉按名活体闸、
  判死不留证据、进世界顺序改回去、L1 短语退回旧措辞 —— 每条都让对应用例变红）。
- 受影响子集 `run_tests_for.py --changed` 全绿，唯一红灯是既有的
  `test_packaged_exe_is_not_stale`（Nuitka 产物 12-06 13:05 落后于 `tools/*.py` 12-06 21:36，
  **本轮之前就红**，与本次改动无关）。
- C# Release 编译 0 错误（4 条 CS1668 是本机 LIB 环境变量指向不存在目录的既有警告）。

**没验证**

- **未实机**。写本记录时游戏与 `AgentLoopServer` 正在运行（18:07 启动），所以**没有部署**：
  DLL 三处未拷、Python 未重新打包。关系人称、死亡误判、「临时」页加载态、已故行四处都要进游戏验。
- `known.json` 老数据里已故行的关系标签：翻面在渲染侧做，老快照也会被改对 —— 但这条只在代码层推演，
  没有真机读到过一张「已故 + 有关系」的快照行。

## 收尾时要注意

- 部署前必须先关游戏（否则 `AgentLoopServer.exe` 被占用，`--deploy` 直接 `PermissionError`）。
- 改过 `agent/system_prompt.py` ⇒ 游戏里跑的是打包产物，不重新打包则 L1 关系短语不生效。

