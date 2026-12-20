# 开发日志

## 2026-12-18 · v1.2.6

- 设置面板重新分区，保留模型配置、测试连接和保存流程。
- 通讯录调整关系筛选和自建分类，同一存档优先显示已加载的名单，重复回包不再重画列表。
- 改善工具和思考文字的可读性，修复「可做的事」侧栏滚动内容越界。
- 更新「须知」的入门说明和公告，采用随模组安装的目录版服务。

## 2026-12-15 · 对话窗组件迁入预制件（预制件管外观，代码只管逻辑）

- 为什么：对话窗里有一批节点是 C# 在 `Init`/`Show` 里运行期现搭的 —— 右侧「可做的事」侧边栏
  （`ToolPanel`）、左侧「修改压缩纪要」面板（`CompactEditPanel`）、顶栏「须知」钮（`NoticeButton`）、
  @ 候选浮层（`MentionPickPanel`）、图片附件预览条（`ImageAttachPreview`）、「↓ 新消息」浮钮
  （`ChatUiBuilder.MakeNewMsgButton`）、内心思量/压缩纪要折叠行（`ThinkGroup`/`SummaryGroup`）。
  外观散在代码里，预制件里看不见，改配色/尺寸要重编译；也与 `NoticePanel` 刚做完的
  「预制件是唯一外观真源」不一致。
- 预制件：新增 `scripts/dev/prefab_patch_chat_components.py`（幂等、自带 verify、占 889 号段），
  往 `UIChatAi.prefab` 补了 234 个对象（文档 264 → 498）：
  - `BG/NoticeBtn`、`BG/ToolBtn`（克隆 CompactBtn，出厂隐藏，x 分别 -321.8 / -249.8）；
  - `BG/ToolSidePanel`（300 宽，顶边 760，Head/Title/Close + Scroll/Viewport/Content + 滚动条 +
    `Templates/Row`,`Group`）；Scroll 透明命中层 α=1/255，Viewport 修成满铺并带 RectMask2D；
  - `BG/CompactEditPanel`（600 宽，Head/标题/Close + Field(RectMask2D)/EditInput（克隆 ChatInput，
    MultiLineNewline / 20000 字）+ Status + Send）；Field 改为四边拉伸；
  - `BG/Scroll/NewMsgBtn`、`BG/Input/MentionPick`（Row 模板）、`BG/Input/AttachPreview`（Thumb 模板）、
    `BG/Templates/ThinkGroup`、`BG/Templates/SummaryGroup`。
- C#：`ChatWindowRefs` 加 23 个字段；`AbChatPanel.CollectRefs` 取全部新路径（可选节点日志同步扩）；
  `ToolPanel` / `CompactEditPanel` / `MentionPickPanel` / `ImageAttachPreview` / `NoticeButton` 改成
  `Bind` 预制件节点、克隆模板行，删除运行期建树/克隆按钮/克隆输入框的代码
  （`ToolPanel.cs` 651→370 行、`CompactEditPanel.cs` 753→470 行）；
  `ThinkGroup`/`SummaryGroup` 从 `ChatTemplates`（预制件模板）实例化；`ChatWindow.Init` 只做绑定；
  `RefreshNewMsgBadge` 直接用 `_r.NewMsgButton`；删除 `ChatUiBuilder.MakeNewMsgButton`。
- 测试：`tests/test_chat_components_contract.py`（新增 45 条：节点齐全/出厂隐藏/几何/组件类型/
  模板结构/补丁幂等/CollectRefs/Refs 字段/面板不现搭/Init 绑定）；改写
  `test_tool_sidebar_contract.py`、`test_compaction_ui_contract.py`、`test_mention_pick_contract.py`、
  `test_new_msg_button_contract.py` 中绑定到旧源码字符串的断言为预制件断言；
  `scripts/dev/mutate_check_tool_sidebar.py` 的 8 处变异目标同步到 `Bind`/补丁脚本。
- AB 重打：4 bundle、依赖数 0，`uichatai.ab` 文件 md5 `a6882ebc…`；三处部署 md5 一致；
  Release DLL（md5 `f1b731f7…`）部署完成。注意：**本次未实机**。

## 2026-12-15 · 须知面板 UI 优化：干净底图 + 卡片代码拆分 + 多状态渲染

- 为什么：上一轮渲染出 `UINoticeAi_render.png` 后发现 `panel_bg` 四角的大块墨色云纹正好压在
  「须知」标题、版本号、页签、✕、页脚和右上「新」标签上，文字被遮得看不清；且预制件内容区是空的，
  只看预制件发现不了「有内容时长什么样」。
- 底图：从 `panel_bg.png.png` 复制出 `Assets/art/notice_bg.png`（1448×1086），把四角墨云纹
  （TL/TR/BL/BR 四块矩形，34px 羽化）用纸纹重绘掉，保留双线外框和宣纸纹理；新 `.meta` guid
  `3912e8598c144eceab61c9943cc74912`、`assetBundleName: ab/ui/uinoticeai.ab`；
  `UINoticeAi.prefab` 的 Window.Image 改引用它；`panel_bg.png.png.meta` 清空 bundle 名；
  `ABBuildRunner` 改登记 `NoticeBgPath = Assets/art/notice_bg.png`。
- 卡片逻辑拆出 `csharp/UI/NoticeCards.cs`（318 行，只依赖 Unity + NoticeContentCore/Theme）：
  `NoticePanel.cs` 从 1235 行降到 657 行；面板调 `NoticeCards.Fill(r.Content, tab, _renderSeenSeq)`。
  拆出的原因之一是让 AB 工程编辑器预览能编译并运行**同一份真代码**。
- 预览渲染：`Assets/Editor/UiPreview/`（`UiPrefabPreview.cs` + `UiKit/ChatUiBuilder/BubbleTextCore/
  Theme/NoticeCore/NoticeContentCore/NoticeCards` 副本 + `PreviewStubs.cs`），菜单
  「游戏工具/预览/渲染须知两页」「渲染须知更新公告」把预制件实例化到 Screen Space - Camera
  临时 Canvas、调 `NoticeCards.Fill` 填真实内容后相机渲染到 `Assets/Screenshots/UINoticeAi_guide.png`
  与 `UINoticeAi_updates.png`。副本同步脚本 `scripts/dev/sync_ui_preview.py`。
- 视觉核对（1440×1280 渲染）：新底图无角饰后标题/页签/✕/页脚/「新」标签全部清晰可读；
  使用须知页段落卡（标题/正文/青瓷竖条）、更新公告页版本头（更新时间/作者/「新」标签）与编号条目卡
  排版正常。已知小瑕疵：卡片外壳用的 12×12 透明圆角九宫格被双线性放大后，卡片四角有灰白过渡斑
  （不影响阅读，属皮肤细节，暂不动）。
- 测试：`test_notice_panel_contract.py` 底图 guid 改为 `notice_bg`；`test_theme_contract.py`
  宣纸主题存在性检查同时看 `NoticePanel.cs` 与 `NoticeCards.cs`；全量 2520 passed, 4 skipped。
  （`test_team_tool_contract.py::test_dialog_shell_exists_for_every_window_id` 为本轮之前已知失败。）
- AB 重打：4 bundle、依赖数 0、`uinoticeai.ab` hash=`441c5134…`，manifest Assets = prefab +
  `Assets/art/notice_bg.png`；三处部署 md5 一致（文件 md5 `3cce3136…`）；Release DLL 部署完成。
  注意：**本次未实机**。

## 2026-12-15 · Unity MCP 补回截图入口 + UINoticeAi 视觉核对

- 为什么：想用 MCP 截 `UINoticeAi.prefab` 的实际渲染，发现截图链路断了。根因是**服务端与
  Unity 插件版本不同步**：服务端是 `uvx --from "mcpforunityserver>=0.0.0a0"` 从 PyPI 拉的
  上游原版 10.3.0，把 `manage_scene` 的 `screenshot` 挪到了 `manage_camera`
  （`manage_scene.py` 的 `action` 是 `Literal[11 项]`，注释写明 "use manage_camera"）；
  而 Unity 侧 2020.3 适配（`UNITY_2020.3_BACKPORT.md` §二）把上游 `Editor/Tools/Cameras/`
  整体删了（含 `ManageCamera`）⇒ 服务端转发 `manage_camera` 时 `CommandRegistry` 查无
  handler。
- 修复（只改 Unity 侧，服务端不动）：新增 `Editor/Tools/ManageCamera.cs`
  （`[McpForUnityTool("manage_camera", AutoRegister=false)]`，仅 `ping` /
  `screenshot` / `screenshot_multiview`；后两者把参数转给 `ManageScene.HandleCommand`，
  multiview 追加 `batch=surround` + `includeImage=true`，不引入 Cinemachine 依赖），
  补 `.meta`、加进 `MCPForUnity.Editor.csproj`、`UNITY_2020.3_BACKPORT.md` 记第七节。
  用 Unity 2020.3 自带 Roslyn `-langversion:8.0` 编整个 Editor 插件 0 错误。
- 截图：Scene View 只画 UGUI 线框不画 overlay 图形（3D 视角），改用临时 Editor 预览脚本
  `Assets/Editor/UiPreview/UiPrefabPreview.cs`：实例化到 Screen Space - Camera 的临时 Canvas，
  `cam.Render()` → RenderTexture → `Assets/Screenshots/UINoticeAi_render.png`。
  渲染图核对：宣纸底、标题/版本号/页签/下划线/发丝线/✕ 的位置字号颜色与旧 `BuildTemplate` 一致。
- ⚠ 坑：在预制件隔离模式里临时 `SetActive(true)` 截完图，Unity 的「自动保存」把 Dim/Window
  写回了预制件；已重新隔离打开、设回关闭并保存，文件恢复到 46192 B，35 条契约测试全绿。

## 2026-12-14 · 须知面板改真预制件（UINoticeAi.prefab，第 4 个 AB bundle）

- 为什么：`docs/features/ui-build-source.md` §五待办 —— `NoticePanel` 声明 `PrefabKey="UINoticeAi"`、
  走 `g.ui.OpenUI()`，但 `Assets/Resources/UI/` 下没有这个预制件；它每次运行期
  `BuildTemplate()` 现搭一棵树（1235 行文件里的一大半）再用 `ModAbRes.PutRuntimePrefab` 塞资源表。
  同一份界面两套定义（代码树 vs 真预制件）必然漂移，且没法用 Unity MCP 直接改。
- 做法（全程 Unity MCP，`127.0.0.1:8090`）：`manage_gameobject create` 建 19 个节点 →
  `manage_components set_property` 设锚点/尺寸/字号/颜色/Button/ScrollRect/VLG/CSF →
  `manage_gameobject modify set_active=false` 关 Dim/Window →
  `manage_prefabs create_from_gameobject` 落成 `Assets/Resources/UI/UINoticeAi.prefab`
  （根激活、无 Canvas/CanvasScaler/GraphicRaycaster、全部 layer=5、Window 引用 `panel_bg` 精灵、
  字体沿用现有三件的内置 Arial）。
- C# 侧：删 `BuildTemplate`/`TryLoadPaperSprite`/`BuildTitleBar`/`BuildTabs`/`MakeTab`/
  `BuildScroll`/`BuildFooter`/`NewButton` 一族（约 250 行）与不再被引用的 8 个版面常量；
  `EnsureResident` 改走 `ModAbRes.EnsureInjected(PrefabKey)`；`ModAbRes.UiPrefabs` 加
  `UINoticeAi`，顺手删掉已无调用方的 `PutRuntimePrefab`/`LoadFirstSprite`；
  `UpdateTabVisual` 把页签文案/版本号从 `NoticeContentCore` 写回节点（文案唯一真相不变）；
  实例装配后补 `UiKit.AuditSoon(..., "Notice")` 自检。
- 打包：`ABBuildRunner` 新增 `ab/ui/uinoticeai.ab`（`UINoticeAi.prefab` + `panel_bg.png.png`）；
  底图从 chat 包挪来 —— 同一张图只能属于一个 bundle，同包才能自包含零依赖。
  `panel_bg` 原先只有 `NoticePanel.LoadFirstSprite` 在取，删除该调用后挪包不影响 chat。
- 验证：MCP 菜单重打 AB → 日志 `索引内 bundle 数 = 4`、四个包 `依赖数=0`，
  `uinoticeai.ab` hash=`9e5b6a2e…`、manifest Assets 含 prefab + panel_bg；三处部署 md5 一致
  （`uinoticeai.ab` `4908bc31…`）；C# Debug/Release 0 错；`test_notice_panel_contract.py`
  7 条引用已删方法的断言改写为对预制件的断言（无 Canvas 三件套/根活子关/层全 5/
  透明点击区 α=1/255 且 Transition=None/Scroll 命中区+RectMask2D/ScrollRect 引用有效/
  底图引用/runner 登记）。注意：**本次未实机**，需重启游戏看须知面板能否正常打开与滚动。

## 2026-12-14 · 发行 exe 降杀软误报（元数据 / 图标 / 解包目录）

- 为什么：VT 上 `44bbd9c8…`（18.02 MB）被 **5/68** 家标记。逐家看全是 ML/启发式 ——
  Symantec `ML.Attribute.HighConfident`、TACHYON `ML:Win64/Generic.T5`、
  Trapmine `Malicious.high.ml.score`、Elastic「恶意(高自信)」、McAfee 的通用族名
  `Win/Malwarex.EFG`。**没有一家命中真实木马特征码** ⇒ 触发点不是"内容有毒"，
  是"形态可疑"。这个区分决定了改**形态**有用、改**代码**没用。
- 当时产物形态（逐条都是 ML 输入特征）：`.rdata` 18.7 MB / 熵 **7.998**；资源表**只有**
  `MANIFEST`（无 VERSIONINFO、无 ICON）；无签名；导入表仅 2 个 DLL；manifest 里还是
  Nuitka 占位名 `Mini`。
- 改动（`scripts/build_exe_nuitka.py`）：① 六件套 PE 元数据
  （company/product/file-version/product-version/file-description/copyright）；
  ② `--windows-icon-from-ico=docs/images/app.ico`（6 尺寸）；
  ③ `--onefile-tempdir-spec={CACHE_DIR}/{PRODUCT}/{VERSION}` + `--onefile-cache-mode=cached`
  —— 消除"每次启动往随机 `%TEMP%` 丢一个 exe + 一堆文件再执行"的 dropper 行为
  （正是微软在 Nuitka #3842 里给的判据原话）。
- **三个实测得来的硬限制**：① `--company-name`/`--product-name` **只能 ASCII** ——
  中文会让 Nuitka 写进 UTF-8 无 BOM 的 `build_definitions.h`，cl 按 cp936 读 →
  `error C2001: 常量中有换行符`，构建失败；`CFLAGS=/utf-8` 与 `CL=/utf-8` 均无效。
  `--file-description`/`--copyright` 走 ctypes UTF-16 路径，**中文没问题**。
  ② 缓存复用按**逐文件 CRC32** 校验（实测：篡改缓存里的提示词，重启后自动写回原文），
  所以"改了代码没升版本号也不会跑到旧内容"。③ 并发冷启动安全（4 进程同时冷启无冲突）。
- 加 `verify_metadata()` 构建后自检：资源表必须有 `RT_VERSION`(+`RT_ICON`)、
  且 CompanyName/FileDescription 的 UTF-16 字节真的在产物里，**不合格即构建失败**。
  理由与 AB 那次"日志说 done、实际打出空包"同源 —— 这些参数删了产物照样能跑。
- 验证：新产物 `c74db1cc…`（19.44 MB），资源 `{3,14,16,24}`，VERSIONINFO 八字段齐全
  且中文描述正确；`--selftest` exit 0，`data_root` 已是
  `C:\Users\<用户>\AppData\Local\BahuangAgent\1.2.5\agent_loop`（不再是随机 `Temp\onefile_*`）；
  缓存的 prompts 里**无 .py/.pyc**（源码保护不受影响）；泄漏闸三项判据全清；
  已部署游戏目录 + 编辑器工程两处（md5 一致）。
- 新增契约测试 6 条（`test_pack_backend_contract.py` ⑥ 段），把"参数被删/被改成
  易变占位符/自检变哑"三种情形钉死。全量 pytest **2565 passed, 7 skipped, 1 failed**
  （那 1 个是既有的 `test_dialog_shell_exists_for_every_window_id`，读游戏 Excel，与本次无关）。
- ⚠ **不承诺"不再报毒"**：高熵压缩载荷是 onefile 固有形态，与加壳同形这件事改不掉。
  本节做的是把**能填的、零代价的特征**填掉。真被报了，处置顺序见 PACKAGING.md §9。
  `--standalone` 仍是唯一能真正绕开该判据的路（微软原话），仍备案未启用。

## 2026-12-12 · 通讯录关系人称 / 死亡误判 / 临时页加载中（fix/contact-relation-and-dead-gate）

- 为什么：用户报五件事 —— ① 我是某 NPC 的师父，通讯录他那一行却写「师傅」（人称反了，其余关系同理）；
  ② NPC 没死，对话却提示「也许是已经遭遇了不测」；③ 通讯录「临时」页永远显示「加载中」；
  ④ 加了好友的 NPC 死后从通讯录消失（**不正常**，设计上死者必须留行）；⑤ 结成师徒后 L1 玩家段写
  「你与他结着师傅之谊」，没说清谁是师傅谁是徒弟。
- **③ 与 ④ 是同一个根因**（真机 `Player.log` 钉死）：`OnIntoWorldEvent` 里 `ContactDuty.ResetForWorld()`
  排在 `FillWorldIdentity` **之后**，把刚宣告的回包判废基准 `_expectedWorld` 抹掉；
  `WorldMatches` 对空基准 fail-closed ⇒ 进世界后四条重拉（名单/会话索引/隐藏/关系层快照）整局被判废，
  而 `_mirrorWorld` 同为空串 ⇒ 连「尚未取得存档身份」的提示都不出。修法：作废挪到宣告身份之前。
- ① 行副标题读的是 **NPC 自己的关系簿**（`GetRelation(player)` = 「玩家是他的什么」），原样贴到这位 NPC
  的行上就反了。新增纯核 `RelationLabelCore.CounterpartCn` 在**渲染侧**统一翻面（活人行与已故行同源），
  存储侧（`known.json`）一个字不动 —— 改存储的话老快照里已死的人永远翻不回来。
- ② 旧 `IsDead` 在 id 没命中账本时**按名遍历死亡账本**，而收件人判定拿到的 id 常为空 ⇒ 同名死者在世时
  活人被判死。用户复报「实际上不存在同名」⇒ 剩下的可能是**账本里有他的记录但人还活着**（账本是存档
  数据，引擎只在 `WorldUnitBase.Die()` 里 `AddUnitDie` 记一笔"发生过死亡"，与当前世界容器不保证同步；
  登记表给的 id 也可能陈旧）。判据因此收紧为**活人优先**：按 id **或按名**只要还找得到活人，账本一律
  不看；世界里确实没有他，账本命中才作数（纯核 `DeadJudgeCore`），账本定位仍只走 `FindDead`。
  代价：真死者若有活着的同名者会被当成活人。判死另留一行证据日志（哪条路命中、账本 id / 账本名）。
- ⑤ `SystemPrompt._relation_phrase` 对有方向的关系改写成「{ta}是你的X」（师傅/徒弟/父母/子女/私生子女/
  义父母/义子女），对称关系与「不是关系的关系」措辞不变。
- 验证：C# 新增 `RelationLabelCoreTests`（22 断言）+ `DeadJudgeCoreTests`（26 断言）全绿；
  Python 新增 `tests/test_contact_relation_direction_contract.py` 13 项全绿，变异验证 8/8 捕获；
  受影响子集（`run_tests_for.py --changed`）除既有 `test_packaged_exe_is_not_stale`（Nuitka 产物 12-06
  落后于 `tools/*.py`，本轮之前就红）外全绿；C# Release 编译 0 错误。
- 没验证的：**未实机**（游戏与服务当前正在运行，未部署）；关系人称、死亡误判、临时页与已故行都要进游戏
  验一次。详见 [journal](journal/2026-12-12-通讯录关系与死亡判定/README.md)。
## 2026-12-11 · 通讯录分类实机三轮修复（滚动容器定案 / 胶囊池 / Lover=道侣）

- 为什么：首版实机三轮反馈——胶囊不显示、显示后叠影、"道侣"分类导入报无人（用户亲族树里四位 Lover 关系明明标在道侣框下）。
- 定案一：运行时 AddComponent 的 ScrollRect+RectMask2D 在本游戏 UI 宿主下**子节点全部不渲染**（诊断：布局/尺寸/sprite/激活全正常，绕过链的手动胶囊当场可见）→ 筛选条/下拉卡/导入卡全部改手动摆位、无滚动无遮罩。
- 定案二：`Object.Destroy` 帧末生效，同帧两次重渲必出两批胶囊叠印 → **胶囊池复用**（只建一次，每轮改文字/位置/配色/重绑，多余隐藏），物理上杜绝同框。
- 定案三：游戏自己的关系匹配 `道侣 = relCn=="道侣"||relCn=="情人"`（反编实锤）→ 内置分类七改六，删"情人"，Lover 归道侣；Python/C# 两侧同步，跨语言契约钉住。
- 附带：面板运行时放大 500×800（用户授权"UI 可以扩展"），字号 14，一行十胶囊自动换行。
- 验证到哪：C# 判据核 33 断言、Python 分类 17 项、编译 0 警 0 错；已部署（DLL `93be074e…`）。
- 没验证的：放大版式与导入链路待睡醒实测（游戏已按用户要求关闭）；AI「玩家名录」段未实测。

## 2026-12-10 · 通讯录分类筛选 + 自建分类 + AI 感知（feat/contact-categories）

- 为什么：用户要求通讯录除「好友」外有细分类（道侣/妻子=道侣/亲人/师傅…）、分类筛选、
  玩家自建名录（如"仇人名录"）、每个分类可增删人物。拍板：筛选条放好友页 Tab 下
  （300px 轨道塞不下新 Tab）；自动分类交给玩家管理 + 「导入游戏关系」，曾被玩家删过的人
  导入时走侧边栏逐个/批量确认（墓碑机制，绝不静默复活）；分类并进 L1 上下文让 AI 感知。
- Python：`categories.json`（按存档分档，原子写 + 未定档闸）+ 六个 RPC
  （list/create/delete/add_members/remove_member/import）+ `categories_of` →
  DialogueAgent 注入 `raw["player_tags"]` → SystemPrompt 新增「玩家名录」差分段。
- C#：判据核 `ContactCategoryCore`（关系映射/导入三分/名字校验，零 Unity）；
  `ContactStore` 分类镜像 + 乐观翻转 + `ResetForWorld` 一并清；`ContactDuty` 五组 RPC
  带世界闸；`ContactPresenter` 运行时新建筛选条/胶囊/就地输入层/导入侧边栏（旧 `.ab` 可用），
  新 `PickMode.CatAdd` 复用 SelectBar；分类视图 ✕ = 移出本名录、不套隐藏过滤、候选剔死者。
- 验证到哪：Python 定向全绿（新增 22 条：store 12 + rpc 2 + context 契约 5 + UI 接线 5，
  另更新三条既有护栏形状）；C# 37 工程全绿（新增 ContactCategoryCoreTests 33 断言）；
  变异验证 4/4 捕获（删 RequestCategories/ConfirmPick 分派/隐藏特判/改内置名 各自变红）；
  主工程 0 警 0 错；已部署成对产物（DLL `d48e3c21…` / exe `eb753e12…`）进 ModExportData。
  详见 [features/contact-categories.md](features/contact-categories.md)。
- 没验证的：**未实机** —— 筛选条版式（列表让位 34px 后行区高度）、＋新建输入层打字、
  导入侧边栏勾选确认、分类 ✕ 两段确认、AI 回合里「玩家名录」段实际出现，需重启游戏实测；
  编辑器工程不在本机（F:\mod 不存在），两处编辑器拷贝未同步（下次在编辑器机上导出前需补）。
  本机测试环境缺 openpyxl，`test_team_tool_contract` 两条读配表的用例报 ModuleNotFound
  （与本次改动无关，历史环境差异）。

## 2026-12-10 · 通讯录 C 键改为开/关同键（再按一次收起）

- 为什么：用户实机反馈「按 C 打开通讯录后只能 ESC 关，再按 C 无反应」。09-24 的"只开不关"是当时需求，现按新需求改为同键切换；对话窗/配置/须知顶层仍不响应，搜索框打字、战斗、剧情闸三道拦阻对关闭同样生效。
- 改法：判定核 `HotkeyCore.Decide` 增 `contactsTopmost` 入参与 `Decision.Close` 方向；接线按方向分流 `RequestOpen`/`RequestClose`（新入口，先 `ClearPending` 防"关掉后挂起意图又把它弹回来"，关闭复用 `ContactPresenter.Hide()` 与 ✕/ESC 同一条收口）；面板名常量化进 `OwnUiProbe`；须知文案同步。点「传」按钮的开关语义与挂起兑现路径一字未动。
- 验证到哪：主工程 0 警 0 错；HotkeyCoreTests 53 断言（新增关闭分流 12 条）；契约+须知 49 项；变异 3/3 捕获（含一轮宽松断言漏网后收紧）。已部署成对产物（DLL `5ad54de1…` / exe `92aa3a98…`）进 ModExportData。
- 没验证的：**未实机** —— 按 C 开/再按 C 收起、搜索框打 c 不误关、战斗中被拦，需重启游戏后实测（用户操作）。

## 2026-12-06 · 打包部署 + 打包形态插件加载实证

- PyInstaller 快速打包开发档（15.8 MB，泄漏扫描通过）+ Nuitka 发行档（4.6 分钟）；部署 exe（md5=d21e6508…）+ DLL（md5=e8b0b6a9…）进游戏目录，编辑器两处补齐三处 md5 一致；staleness 检查转绿。
- **Phase 3 核心风险实证**：临时启用 x_dice 起打包 exe 服务，日志出现「插件已加载：x_dice v1.0.0（entry sha256=231d47c7…）」——证明 PyInstaller frozen 形态下 importlib 加载外部 entry.py 正常，即插即用成立。验完恢复用户 config、停服务。
- 没验证的：游戏内 UI/确认窗反馈链/内置工具实机回归需用户启动游戏验；通用确认段 +220 的 ModExcel 条目需编辑器导出。

## 2026-12-06 · 接口层三期：插件发现/加载（feat/tool-registry）

- 为什么：一/二期让新增工具只改一处，但仍要改仓库代码。本期让扩展工具**放个插件目录就启用**：用户数据根 plugins/<id>/（plugin.json + entry.py），config.plugins.enabled 显式启用，注册表装配期自动加载，插件工具自动接好全部接线点。
- config/plugin_loader.py：校验 manifest（id/版本/api_version/entry）→ 动态 import → register(host)。四条安全边界：显式启用（默认空=零回归）/失败隔离（内外两层 try-except）/留痕（LOADED 记 sha256）/版本闸。PluginHost 最小权限。示例 examples/plugins/x_dice/。
- 验证：test_plugin_loader.py 14 项；变异 5/5 捕获（含穿透纵深防御的双层变异）；端到端插件自动加载→进模型工具表→真实回合执行+渲染。Python 全量 2458 通过/36 跳过/1 失败（exe staleness，与代码无关）。详见 [features/tool-registry.md](features/tool-registry.md) §7。
- 没验证的：打包形态（Nuitka/PyInstaller）外部 .py 动态 import 待打包后实测（开发机已验证）；C# 插件 DLL 加载是后续期；未真机；exe 未重新打包。

## 2026-12-06 · 接口层二期：C# 工具注册表（feat/tool-registry）

- 为什么：一期收编了 Python 侧，但碰游戏世界的新工具仍要在 C# 改 switch/IsActionTool/BattleFlowCore.Grade/ActionWatcher 多处硬编码清单。本期把 C# 侧也收编进注册表：一个扩展游戏工具 = 实现 IToolExecutor + 注册一份 ToolMeta，分发/忙碌闸/战斗闸/完成开窗全部自动接线。
- 纯核 ToolRegistryCore（零 Unity/Newtonsoft，可独立单测）+ 接线层 ToolRegistry；ToolVerdict 枚举移进纯核共享。内置零行为变化（保留 team 两处既存差异）；扩展动作工具战斗处置默认 Queue（保守）。通用确认段 ModIds +220，反馈链（DramaGate/WsClient 挂起补发）与工具名无关零改动复用。
- 验证：ToolRegistryCoreTests 45 + BattleFlowCoreTests 126 + 全量 C# 36 工程全绿；8 条接线契约；变异 9/9 捕获；端到端模拟扩展游戏工具穿越 Python 闸门+身份注入+路由 C# 桥+结果回传。Python 全量 2444 通过/36 跳过/1 失败（exe staleness，与代码无关）。详见 [features/tool-registry.md](features/tool-registry.md) §6。
- 没验证的：未真机（C# 执行/确认窗/回传需打包 DLL 部署后实机）；exe 未重新打包；通用确认段 ModExcel 条目需编辑器导出。

## 2026-12-06 · 接口层一期：Python 工具注册表（feat/tool-registry）

- 为什么：新增一个工具过去要手改十几处（schemas 四份清单 / unit_refs 指人表 / catalog 目录 / text_render 渲染器 / room_flow 群聊特判 / dialogue_agent 忙碌闸与落定特判 / bridge 桩 / system_prompt 装配），漏一处就静默出错。本期把全部接线点收敛成一份 ToolSpec，注册进注册表，各消费方改读注册表——**新增扩展工具只需注册一份 spec，按 kind 自动接好忙碌/群聊/结构/身份/渲染/目录/执行各闸门**。
- 内置零行为变化：注册表是聚合视图（schema/渲染器同一对象，非复制），内置 10 工具派生视图与既有单一来源逐字一致。扩展动作工具群聊默认 block（绝不绕过同意）。
- 验证：定向 414 通过；全量 2436 通过/36 跳过/1 失败（唯一失败是 exe 未重新打包的 staleness 检查，与代码无关）；变异验证 12/12 捕获。详见 [features/tool-registry.md](features/tool-registry.md) 与 [journal](journal/2026-12-06-接口层架构调研/第一期实现-Python工具注册表.md)。
- 没验证的：未重新打包 Nuitka exe、未真机（本期纯 Python 逻辑，单测+变异已覆盖）；C# 执行注册表与扩展游戏工具的战斗闸处置是 Phase 2/4，本期未做。

## 2026-12-06 · 接口层架构调研与改造方案（feat/interface-layer）

- 为什么：现有双端架构分层已到位，但"加一个工具要动 16 处、换 UI 要改硬编码指向"，第三方无法即插即用。本轮调研全部耦合点并产出接口层方案：三类注册表（Python 工具契约 / C# 工具执行 / C# 面板与事件路由）+ 两个插件加载入口 + 皮肤 AB 覆盖目录，六期分期落地。
- 产出：[调研与方案](plan-interface-layer.md)（已登记文档索引计划区）+ [journal 证据基线](journal/2026-12-06-接口层架构调研/README.md)（逐条带代码位置）。
- 验证到哪：本轮只新增/修改文档，无代码改动；5 个文档 58 条相对链接校验 0 断链。未跑测试、未编译、未部署、未真机（无代码可验）。
- 没验证的：方案中 Nuitka/PyInstaller 两档外部 .py 动态 import、C# Assembly.LoadFrom 插件可行性均为**待实测**项（Phase 3/4 硬验证），未写成护栏。

## 2026-12-05 · 好感负值写入 / 书籍秘籍可见 / 索要灵石上限

- 好感未知哨兵由 `-1` 改为 `int.MinValue`：负好感是 `-300..-1` 的合法值域，旧写法把"已结怨"误判成"读不到"，`add_intim` 在负好感下整笔不落刀，结果恒显示"实得 0、档位系数吃光"。
- 背包取名改为 `propsItem.name → propsInfoBase.name → MartialData.martialInfo.name` 三级：反编确认秘籍 `propsID=0`、`ItemProps` 无 0 号行，`propsItem` 恒为 null，旧代码直接跳过整类书。
- 背包分类按实际 `ItemProps.type` 修正为 1丹药 / 2秘籍 / 3装备 / 5材料 / 其余其他，货币(0)不再混入分类（旧版把材料塞进"其他"）。
- `item_acquire` 讨要数量上限 9999 → 99999999（灵石即金额），`items` 形态同步放宽。
- C# Release 编译 0 错误；新增 `tests/test_inventory_books_contract.py`，好感接线契约同步更新，定向测试 19 项通过。已部署 DLL 与 Nuitka exe（md5 `69f8fca2…` / `4bb25c82…`），待实机复现确认。详见 [journal](journal/2026-12-05-好感负值与秘籍可见/README.md)。

## 2026-11-27 · v1.2.5（战斗生成识别修复）

- 将队友控制器识别移至无布尔参数的 NPC 初始化入口，生成命令成功结束后登记实际参战身份，保留死亡及战后处理；嵌套调用、异常与重读均隔离识别范围。
- 移除带布尔参数的静态生成入口挂钩，避免原生参数误读导致部分战斗冻结。
- 版本号三处同步为 1.2.5，须知新增 Seq=10、署名南枝，唯一条目为「修复进入部分战斗会异常导致战斗冻结」。
- Release 编译零警告错误，92 核心、32 接线、12 变异与 14 原生参数实验通过；C# 全量 35 工程通过，Python 定向 135 通过/2 跳过，全量 2396 通过/42 跳过/4 项既有本机环境失败。
- 本轮仅更新本地源码与构建产物；没有替换游戏中的对照 DLL 或推送远程，新接线的游戏内验收步骤见 [修复记录](archive/2026-11-27-战斗生成登记与原生布尔桥接修复.md)。

## 2026-11-25 · v1.2.4（纳入队友战斗修复，公告署名南枝）

- 版本号 `1.2.4` 三处同步：`csharp/app/About.cs`、`agent_loop/__init__.py`、`NoticeContentCore` 最新公告。
- 须知新增 1.2.4 公告，作者署「南枝」，只写玩家可见的现象：克隆友军、参战判定、决斗表态。
- 须知新增「致谢」一节：感谢南枝修复队友参战与重伤判定、优化组队流程。
- 公告条目不写内部实现（钩子延后挂载、重试次数、跨场清理），这些留在归档文档里。
- 代码内容来自 [2026-11-24 队友战斗身份与生命周期修复](archive/2026-11-24-队友战斗身份与生命周期修复.md)；其「尚未完成的实机回归」一节仍然有效。

## 2026-11-24 队友战斗身份与生命周期候选修复

- 保留现有组队分层，区分列表登记和原生实际生成；实际生成成功才置入场标志，受伤效果与战后处理只认真实参战者。
- 改为按本模组命令归属添加内部参数，在执行时映射实际位置；原生 CallQueue、附加命令、延时与上下文保留。
- 重伤页钩子就绪后至多尝试三次，失败至少间隔一秒；部分失败撤销，类型初始化失败明确提示完整重启。
- 编译 0 错误 0 警告；80 核心、24 真实 Harmony 接线模拟、9 变异、相关 Python 58 通过/2 跳过及 C# 全量 35 工程通过。Python 全量 2394 通过/42 跳过/6 项既有或测试设施失败。尚未部署游戏或完成真实多人战斗、正常组队和实际伤者验收。
- [实现与验证记录](archive/2026-11-24-队友战斗身份与生命周期修复.md)。

> **追加写**，最新的在最上面。每次开发做完追加一条。
>
> 这里只记"**做了什么、为什么**"。详细过程在 [`journal/`](journal/)（进行中）
> 与 [`archive/`](archive/)（已归档）。
>
> 格式：日期 + 一句话标题 + 要点 + 指向 journal/features 的链接。

---

## 2026-11-23 · v1.2.3 发行打包（含剧情立绘修复）

**打包**：C# Release DLL（`3e2cdb3f336be647a6e0b982565082f1`）+ Nuitka onefile
`AgentLoopServer.exe`（18.0 MiB，`4d9dc412469d94d5287462208de61e69`）。`pack_release.py --install-to-project`
已铺进 `F:\mod\ModProject_Jgmg5L\ModProject`（exe / prompts / config.example 生成的空 key 配置 / 14 个 .ab /
9 个 ModExcel / cache / 预览图 / 安装说明）。泄漏扫描通过：无密钥、无本机路径、未打包作者自己的 `config.json`。

**发布前修掉两处红灯（都与功能无关，但会挡住全绿）**：

- `test_append_is_much_cheaper_than_rewrite` 用 1000 轮账本时文件只有 0.36MB，固定开销（文件系统/杀软）
  盖过 O(n)，比值退化成 1.1 倍 ⇒ 误红。实测量级：4000 轮 4.5 倍、10000 轮 8.7 倍；规模改为 8000 轮
  （约 3MB，与用例注释原本的假设一致），判据不变。
- 1.2.3 新增 `jie_chu_ren_yi_fu_mu` 让 schema 散文从 6435 涨到 6449。压缩 `value` 段
  （去掉“正负同构 / 逐档 / 以那个为准”，把“这是「请求值」不是实得”压成“请求值不是实得”），
  保留三处契约测试要求逐字存在的 op 名与“不是实得”。

**测试**：`pytest tests/ -q` → 2398 passed / 36 skipped；C# 34 个测试工程全绿；依赖快照已重采
（11-21 的 journal 移到 `archive/journal/` 后一直没重采，`vanished_sources` 报过一条假删除）。

**未验证**：编辑器「导出模组」产物里是否带着 `ModCode/dll/MOD_Jgmg5L.dll`（打包脚本自己标注的唯一未实证项，
只能在编辑器里导出一次核对）。

---

## 2026-11-23 · 原生剧情窗第二句两侧立绘/名签变成同一人

**症状**：同一段剧情翻到第二页（23205 → 23206，配表两侧都是「运行时取人」），左右两个立绘位画成同一个人，
名签也同名。第一页正常。装本模组才出现。

**前两次修复都没压住**（记录在案，别回退成它们）：

- 在 `InitData` 之前把 `DramaData.unitLeftID/unitRightID` 归零 —— 日志证明那时它们本来就是 0，脏值是在
  `InitData` 内部写进去的（克隆出来的「对话」按钮带着预制件组件被 `SetActive(true)`，是头号嫌疑，未逐一定位）。
- 结果级纠偏「右名签 ≠ unitRight 名 → 归零 ID + `UpdateUI()`」—— 命中了但画面没有任何变化，说明
  `UpdateUI` 重走的是同一条被写脏的解析。

**定案与修法**：`UpdateUnit(..., int id, bool isLeft)` 的 `id` 决定画谁（1=玩家、0=运行时按侧取、11=unitLeft、
12=unitRight，见 `docs/archive/2026-10-19-队友重伤与死亡链路.md` §11）。新增第二个 Harmony Prefix
`TeamContainerInject.DramaUpdateUnitSlotPrefix`：只在这侧 `id==0` 时按侧别改写成 11/12，两侧单位为空或本来
是同一人（单人页、独白页、190）不动；侧别用实参名签 `Text` 与 `textLeftName/textRightName` 比指针判定，
不依赖游戏传的 `isLeft`。与 190 那条前缀**分开挂载**，参数绑定失败不会牵连 190。

**真机验证（14:59）**：启动行出现 `0/0 立绘位=已挂(Prefix)`；23205 与 23206 各出现左 `id 0→11` / 右 `id 0→12`；
两页的说话人判定都是 `名签 左="濮阳冷亦" 右="计天明"`，旧的 `立绘位纠偏` 不再出现。

详见 [`journal/2026-11-23-剧情立绘位错人/`](journal/2026-11-23-剧情立绘位错人/README.md)。

---

## 2026-11-23 · 断连判死从未生效 + 压缩冷却单位写错

**断连判死**：`transport/ws_channel.py` 的断连出口把 `self._drop_pending_on_disconnect()`
写成了裸调用。它在 `finally` 里，于是每次 C# 断连都抛 `NameError`：挂起的 RPC 不会被判死
（11-20 的修复从未生效，每条空转 90 秒），下一行「C# 连接已断开」日志也被一起跳过 ——
现场看不到断连。`tests/test_disconnect_contract.py` 只 grep 方法名，10 条全绿却拦不住；
现改为断言接收者（`self.`），并新增一条真跑清理的行为用例（future 必须变
`ConnectionError` 且从表里摘掉）。变异验证：改回裸调用 → 契约红。

**压缩冷却**：`compaction.cool_down` 默认值 `20000.0` 被当秒用（`compress.py` 是
`monotonic() + cool_down`），≈5.5 小时，等于一次会话只自动压一次。按毫秒误写处理，
`config_loader` / `compress` / `server` 三处默认值统一改为 `20.0` 秒。
`tests/test_config_hot.py` 原来那条「cool_down 不能在重建时丢失」因默认值同值而空转
（临时 config 里根本没写这个键），已改成真从配置文件读回。

**顺手补**：`ws_channel.py` 的 `List`、`tools/unit_refs.py` 的 `Set` 补上 typing 导入
（此前靠 `from __future__ import annotations` 压着）。

**未验证**：没有正在运行的 C# 端，断连行为未实机复现；压缩冷却只验到单测与配置读取。
详见 [`archive/journal/2026-11-23-断连清理与压缩冷却修正/`](archive/journal/2026-11-23-断连清理与压缩冷却修正/README.md)。

---

## 2026-11-23 · 兼容严格 schema 网关（`tools: null` 导致 400）

**问题**：接某家严格 schema 的 OpenAI 兼容网关（`https://<gateway>/provider/v1`）时，NPC 只回兜底台词，
日志里一行 `400 - {'error': {'message': 'Invalid input: expected array, received null',
'param': 'tools'}}`。玩家先怀疑是缺 HTTP 头，试过 `x-cli-environment` / `x-cmd-zdr` /
`x-command-code-version` / `x-project-slug` / `x-taste-learning` 全部无效 —— 因为根本不是头的问题。

**定案**：OpenAI SDK 对 `tools=None` 的处理是**序列化成 `"tools": null`**（不是省略键），
严格 schema 网关直接 400（`tool_choice: null` 同样被拒）。而"本轮没有工具"是正常情形
（探针 `tools=[]`、纯聊天回合、压缩摘要都走这条），旧行为在这些网关上必然失败。
`llm/openai_client.py` 新增 `_tool_kwargs()`：空工具列表返回 `{}`（两个键整对省略），
非空返回 `{"tools": [...], "tool_choice": "auto"}`；`_call` / `_open_stream`
（含 `stream_options` 的 `TypeError` 回退分支）/ `chat_completions_create` 共 5 处改用它。

**范围**：只动 `llm/openai_client.py`。另外三条协议早就对：`anthropic_client.py` 与
`responses_client.py` 的 `_body` 都是 `if wire_tools: body["tools"]`，空列表不进请求体。
配置侧同一批"看起来像配错"的坑一并写进 features：`base_url` 填到 `/v1` 那一层
（再深会变成 `.../chat/completions/chat/completions` → 404）、模型名必须用 API id
（面板显示名 → 400 `unsupported_model`）、`403 error code: 1010` 是缺 UA 不是鉴权失败。

**验证**：本地假网关修前 3/3 请求带 null、修后 0/3；真网关 10 项字段矩阵全部符合预期
（`tools:null` 400 / `tools:[]` 200 / 不写 200 / 真 tools 200 且 `tool_calls` 正常）；
端到端用本仓客户端打真网关，探针 `ok=True`、流式正文与 `tool_calls` 均正常、非流式压缩路径正常；
新增 `tests/test_llm_no_null_fields_contract.py` 5 条，变异验证
（`_tool_kwargs` 改回发 null）4 红 1 绿；真机跑 `scripts/server.py` + WS 客户端，
`<model-id>` 一轮拿到正文「在的。传音一道我向来不多用，道友寻我，可是有事？」，日志无 400。
**未验证**：游戏内（C# 侧拉起 + 配置面板「测试连接」）未实机跑；
全量 `pytest tests/ -q` 是 `8 failed / 2366 passed / 17 errors`，其中 6 条 failed 与 17 条 errors
在 `git stash` 掉本次改动后**同样全红**（仓库既有红，含 `.depmap.json` 快照缺失），
故本次判据用"新增 0 红"，未为凑全绿去动无关文件。
详见 [`features/llm-gateway-compat.md`](features/llm-gateway-compat.md) 与
[`archive/journal/2026-11-23-兼容严格schema网关/`](archive/journal/2026-11-23-兼容严格schema网关/README.md)。

---

## 2026-11-22 · 解除义父母关系（`jie_chu_ren_yi_fu_mu`）

**问题**：`social_relation` 能 `ren_yi_fu_mu` 认义父母，却没有对应的解除 op ——
一旦认下，工具层无法撤销；而其余 5 类关系都能解。

**定案**：沿现有解除路径补一个 op：原生 `UnitActionRoleBreakWith` 先试，读回仍在则
字段直写兜底。义父母/义子女在引擎里是**互逆的两种容器**
（`parentBack` = 我的义父母、`childrenBack` = 我的义子女），所以兜底同时清
`npc.parentBack` / `target.childrenBack` 及反向组合，读回也查两侧 ——
只清一侧会留下"对方仍把 npc 当义亲"的半解除，且不报错。

**范围**：对象可以是任意 NPC（`target` 真名），NPC↔NPC 与原来一样走免窗 `DirectBreak`；
对玩家走确认窗。群聊里解除成功仍补一条公开叙述（`REL_BREAK_OPS`）。

**验证**：定向 pytest 190 passed；变异验证（把 `tr.childrenBack.Remove` 改成
`tr.parentBack.Remove`）新契约测试立刻变红，已还原；`dotnet build -c Release` 0 错误。
已部署：PyInstaller 自测档 exe md5 `7add5d46…`，DLL md5 `AE1E3390…`（三处一致）。
**未验证**：真机；原生 BreakWith 是否覆盖 `ParentBack`（代码不依赖它，兜底会接管）。
详见 [`archive/journal/2026-11-22-解除义父母关系/`](archive/journal/2026-11-22-解除义父母关系/README.md)。

---

## 2026-11-22 · 用户数据根外置（v1.2.3 公告）

**问题**：创意工坊整包更新会同步 `ModAssets/`，用户填的 API Key、改过的提示词、自建人设
每次更新都被盖回去；窗口位置、公告水位、剧情账本也可能被清。

**定案**：数据根移到 `%USERPROFILE%\.agent_loop`。优先级
`AGENT_LOOP_DATA` > 用户目录 > 旧 `ModAssets` > Mod 根（源码树 / 手工布局）。
首次启动迁移 **只补缺失、绝不覆盖**：`config.json` / `prompts/` / `window_layout.json` /
`notice_seen.json` / `drama_ledger.jsonl`；`prompts/` 逐文件补缺，作者新增的内置人设能进来，
用户改过的同名文件不动。

**验证**：C# `UserDataMigrationCoreTests` 15 项全过；Python 契约 8 条全过；变异验证
（删「目标已存在」早退 + 把 `File.Copy(..., false)` 改成 `true`）→ C# 3 项红、Python 1 条红。
全量 pytest **2391 绿**、C# **34 个工程全过**、`run_tests_for.py --probe --force` 已重采快照。

**顺带**：修了三处只在 WSL 成立的测试路径假设（`test_big_portrait_contract` /
`test_team_multi_probe_contract` / `test_run_tests_for_contract`），Windows 侧全量不再假红。

详见 [`features/user-data-root.md`](features/user-data-root.md)。

---

## 2026-11-21 · 对话窗拖动 + 历史分页（v1.2.2 公告）

两件用户可见的事：窗口能拖了、开窗不再一次拉全部历史。中间踩了四次"一次没做完整"。

**① 对话窗拖动（位置跨局记住）**

用户 11-21 要"能拖拽、甚至缩放"。定案分两批：A = 拖动（本次），B = 缩放（未做）。

判据拆到 `DragCore`（纯算术）+ `WindowLayoutCore`（窗口切在哪）+ `WindowLayoutStore`（落盘），
都能脱离 Unity 单测。位置存 `ModAssets/window_layout.json`，**不写 config.json**
（那个归 Python 独占解释，两边同写必然互相覆盖）。

三个实机 bug：
- **拖不起来**：`RectangleContainsScreenPoint(w, mp, null)` 的 null 相机只对 Overlay 成立，
  而本面板根 Canvas 是 `ScreenSpaceCamera` ⇒ 恒不命中。同一个坑 `HoverTip`/`DramaAiOption` 各踩过一次。
- **只能往左拖**：钳制用错了锚点公式。AB 版 `BG` 是**居中点锚**，拿右中锚公式钳
  1920 视口算出 `x ∈ [-720, 0]`（正确 `±360`）。现在按锚点分派。
- **一次拖动写了 4 次盘**：说明"松手"在一次连续拖动里被识别了 4 次。改成**关窗才落盘**。

**② 拖动卡（28fps）→ BG 挂独立子 Canvas**

`TickProfiler` 显示我们所有回调 < 1ms ⇒ 卡在渲染层。根因：**UGUI 的重算单位是 Canvas 不是元素**，
改 `BG.anchoredPosition` 会重算整棵子树（N 行消息 + 8 颗按钮 + 侧边栏）。
挂子 Canvas 后拖动只更新变换矩阵。另加写位置降频（`DragStepEpsilon=2`，松手补最后一笔）。

> **这里我犯了一个错，值得单记**：第一版按"父级 raycaster 已覆盖子 Canvas、再加会双倍拾取"
> **不加** `GraphicRaycaster` ⇒ **整个窗的按钮、输入框全点不动**。
> 真实机制：`GraphicRegistry` 按**最近的 Canvas 祖先**分表，raycaster 只查自己那张表 ⇒
> 挂子 Canvas = 新开一张表，不加就是**零拾取**（不是双倍）。
> 更糟的是我把这个错误理解**写进了契约测试**：`assert "GraphicRaycaster" not in code`。
> **错误的设计 + 忠于错误设计的测试 = 全绿**，变异验证也"通过"了（变异方向也是错的）。
>
> 教训：**测试只能验证"代码符合我的意图"，不能验证"我的意图是对的"。**
> 对策是回到运行时事实（Player.log 的 `Canvas mode=... order=...`），不是在源码里找自洽。

同轮还纠正了 `overrideSorting`：第一版写 `true`，理由是"保证先后关系"——
也是推的。日志实测：游戏 UI 层 `ScreenSpaceCamera order=0`、实例根 `WorldSpace order=20`，
**两套渲染模式**。开 `overrideSorting` 会让子 Canvas 变成分离排序条目、脱离父级上下文。
改成保持默认（继承）。对照 `UnreadBanner` 用 `overrideSorting=true` 是**对的** ——
但那是**自建根 Canvas**。同样是 Canvas，根和子结论相反，不能照抄。

**③ 历史分页：从"本地切片"改到"服务端游标"**

第一版做了本地切片（`open_chat` 照旧拿全量、本地只渲染最近 40 条）。用户否决：

> 最终的目标还是新协议，新请求，因为每次都拿全部的消息到客户端这也要等待很久

**他是对的，这是设计缺陷**：本地切片只砍"渲染"，传输+解析一点没省。

真机数据（姜萌账本 43 回合）：`limit=0` → 169 条 / 42.1KB；`limit=20` → 69 条 / 13.5KB。
定案：单聊 20 **回合**、群聊 60 **条**（单位不同不是笔误：群发言没有回合概念）。

**用 `seq` 游标而非 offset**：账本有 `history/delete` 删除注记，删一条其后下标全前移 ⇒ offset 会重复/跳过。

**必须双锚 `(before_seq, before_turn)`**：实测只用一个时翻页出现
`第1页[38..58] / 第2页[18..42]` —— 38、42 在两页都出现。原因是姜萌 43 回合里有 **2 个回合完全没有 seq**
（`initiative` / `turn_error` 这类合成内容），只按 seq 判会把它们当"永远更早"⇒ 每页重复。群聊不需要双锚。

**验证方式是逐条重建**（不是只测条数）：页长 5/10/20/40/58/100 下翻页累积都能
**逐条精确重建全部 169 条**、顺序一致、不重不漏。漏一条就是"某句话凭空消失"，比卡顿严重。

**④ 上划加载的四个实机 bug（用户逐个实测暴露）**

| 症状 | 根因 |
|---|---|
| 入口行不出现 | `RememberHistoryCursor` 只写了 Presenter 的 `_histHasMore`，**从没调 `SetEarlierState`** ⇒ 窗口那边永远是 false ⇒ 连行都不建 |
| 4 秒翻 2 页（"全送过来了"） | 插入后当帧读 `rect.height`（布局未结算）⇒ `added≈0` ⇒ 视口算成 `v=1`（顶部）⇒ 手指还在滚轮上，下一格又满足 `AtTop()` |
| 位置不在"刚上划处" | 同上；改成**延迟一帧锚定** + 锚定期间拦截自动触发 |
| 日期分隔行堆在末尾 | 一个 item 可能新增**两个**节点（分隔行 + 气泡），旧代码只收 `GetChild(after-1)`（气泡），分隔行留在原地 |

另有日期**乱序**（截图：`2年8月3日→3年7月4日→8月19日→2年8月3日`）：`_sepHas/_sepY/_sepM/_sepD`
是跨行累进状态，从新到旧插入时它属于更晚的历史 ⇒ 每条都判成"日期变了"。
修法：插入前清空、插入后复原。

**⑤ 部署这个坑（用户一句话点破）**

用户问「你 python 有打包部署吗」—— **没有**。我改了 Python 源码，但游戏跑的是
`ModAssets/AgentLoopServer.exe`（打包产物）。`DEV_RULES.md` §四 只写了 C# 部署，**完全没写 Python 侧**。

最误导的地方：我当时拿 `limit=20 → 返回 69 条` 当"新代码在跑"的证据。
但 `limit` 是**旧参数**，旧 exe 一样返回 69 条，只是**不返回新增的 `next_before_seq`**。

> **判据必须是"新增的东西出现了"，不是"旧行为还在"。改协议时盯新字段，不能盯新参数。**

已补进 `DEV_RULES.md` §四「Python 侧」：两档打包（开发 PyInstaller 16 秒 / 发布 Nuitka）+ 三个必踩坑
（`--deploy` 会用 stage 里的旧包、exe 被占用会 PermissionError、`[Build]` 那行只验证 DLL）。
§十一 排查顺序第 1 条也拆成 C#/Python 分别判。

**⑥ 须知与版本**

`1.2.1` → `1.2.2`（`About.cs` 与 `__init__.py` 同步）。公告 `Seq=7`，9 条，含并行会话的
群聊 @ / 气泡宽度 / 读档后工具调用自愈。`Guide` 加一节「历史消息往上滚才会出来」
（玩家可能误以为历史丢了；拖动是可发现的自明操作，不单列）。

**验证**：全量 pytest **2419 绿**、C# **33 工程全过**、定向 `--changed` 全绿。
变异验证本功能累计 **40 组**。其中 **4 次第一版没抓住**，全是同一个模式
（断言写成了"符号存在"而注释/别处也有那个符号）：`_restoreDiagLogged` / `_dragAppliedPos` /
`EnsureOwnRaycaster` / `before_turn`。已固化成四条检查清单写进 journal。

**注意**：`room_flow.py` / `ChatFrameQueue.cs` / `ChatFrameTee.cs` / `test_room.py` 是 CRLF 文件，
用 Python 脚本改会把整文件转 LF（假 diff 上千行）。本轮又踩了一次。

---

## 2026-11-21 · 群聊 @ 补全：回车抢键 / 回声去重 / 部署后不验证

三条独立的事，都记在这里。

**① 回车选了候选却把 `@` 发出去（11-21 实机）**

根因是**顺序**：`PollMentionPick` 先重算候选、再看 `IsOpen` 决定吃不吃键。
而单行 `InputField` 按回车会**先 Submit 并自动失焦**（本文件头早有实测记录），
失焦挪走 `caretPosition` ⇒ 同一帧重算算出"光标不在 @ 段里" ⇒ `Hide()`
⇒ `IsOpen` 变假 ⇒ 回车落到发送分支。

实机证据两条互相印证：Python 侧 `@ 解析失败（unknown=[]）`（@ 后为空）、
`Player.log` 里 `@ 补全选中` **零次**（回调没跑过）。

改法：键盘处理挪到重算**之前**；抢键判据从「浮层开着」换成「文本里有一个
还没确定的 @ 段」（`_pickCtx`，只随重算更新，与这一刻的光标无关）。
替换也用 `_pickCtx` 而不是重新 `Analyze` 实时光标。

**② 同一条群消息显示两遍（11-21 用户截图）**

C# 本地气泡画的是玩家**原文**（含 `@名字`），Python 回声里 `@名字` 已被
`strip_mentions` 剥掉，而销账判据是**文本相等** ⇒ 永远不等 ⇒ 画两遍。

这份去重是 09-17 加的，当时判据成立（Python 原样透传）；@ 功能上线后
`run_message` 开始改写正文，接口契约变了而判据没跟上。

改法：Python 在回声帧上额外交 `echo_text`（原文），C# 优先用它销账。
**没有让 C# 复刻剥离规则** —— `strip_mentions` 会吃标点再吃空格再 Trim，
两边各写一套必然漂移且漂移后静默。`ChatFrame` 同步加 `EchoText` 字段，
否则关窗缓冲的消息重放时同一个 bug 会从另一个入口再来一次。

**③ 部署后不再验证（用户 11-21 定规）**

写进 `DEV_RULES.md` §四「部署完就结束」+ `AGENTS.md` 第 4 条。
部署命令跑完、md5 打出来即结束：不解包 exe 查 code object、不 `strings` 查
DLL 符号、不重跑 `--check`、不抽查时间戳。

理由不是省事：md5 判据已经算过一遍，再算一遍不会变准；而"源和目标都是旧代码"
这种情形 md5 挡得住（当年那次误判不是没验 md5，是把"旧参数被接受"当成
"新代码在跑"）。真正证明生效的只有实机跑一次。

同时把 §四 那段解包查 PYZ 的内容**重新定位成排查手册**（只在怀疑"没打进去"时用），
§十一 排查顺序也加了"只在出事了才用"的边界说明 —— 免得下次又把排查手法当常规步骤。

**顺带修掉的既有问题**

- `EarlierRequested` 只订阅、`OnDestroy` 不退订（分页那轮留下的泄漏）。
- 多个 `ChatPresenter` 实例抢同一个静态浮层：非群聊实例每帧
  `Hide()` 会把群聊窗的候选关掉。加 owner 判据（只有建树方能收起）。
- 加 owner 后暴露新漏洞：关窗时 owner 可能是**另一个** presenter，
  `Hide(this)` 直接 return ⇒ 窗口关了浮层还在、`raycastTarget=true` 吃点击且无日志。
  分出 `HideForce()`（越过 owner），用于关窗 / 换 NPC / 退出群聊 / 群解散 5 处。

**测试**：Python 全量 2415 绿、C# 33 工程全过。新增契约测试 10 条，
13 个变异全部转红。三个变异**第一轮没抓住**（断言空转）——
`_pickCtx.HasAt` 在 Esc 分支里也出现，改用正则精确抓 `bool picking = ...;` 才生效。

**注意**：`room_flow.py` / `ChatFrameQueue.cs` / `ChatFrameTee.cs` / `test_room.py`
是 CRLF 文件，用 Python 脚本改完会把整文件转成 LF（假 diff 上千行）。
本轮又踩了一次，已按字节恢复并复核 `lone_LF == 0`。

## 2026-11-20 · APPENDIX 拆解 + archive 扁平化 + features 套模板

**拆掉 `docs/reference/APPENDIX.md`（3264 行）**。它是六个互不相关的文件被拼成一个，用字母编号
硬串起来。拆完删除原文件。

| 原节 | 现在 |
|---|---|
| A 桥契约（196） | `reference/bridge-contract.md`（**去重**：RPC 全表早就在 `ui-interception-spec.md` §3.2） |
| B 日志规约（111） | `reference/logging.md` |
| D.1~D.7 铁律（465） | `reference/csharp-iron-laws.md` |
| D.8~D.27 踩坑（1785） | `archive/` 下 **20 篇**带日期文档 |
| D.28 图片（76） | 删除（已由 `features/image-context.md` 覆盖） |
| E UI 工作流（344） | `reference/ui-workflow.md`（删掉已作废的 `ui_preview` 预览工程段落） |
| G 设计底稿（260） | `reference/design-notes.md`（去重：主动传音/同格确认窗已在 `ui-interception-spec.md` §7.5） |
| H API 速查（88） | `reference/api-reference.md` |

`reference/` 3264 → 1473 行。

**archive 扁平化**：删掉 `bugs/` `audits/` `investigations/` 三个分类目录，
改成"**日期开头，一件事一份 `.md`，多份一个目录**"（与 `journal/` 同一条规则）。
16 个条目 / 28 份文档。新增 `archive/README.md`（索引 + 写作要求）。

**features 套统一模板**：11 篇全部补齐"一句话 + 指路 + 相关代码"，
编号统一为阿拉伯数字（`team.md` 中文数字、`brain-liveness.md` 重复的 `## 8.` 都改掉），
`tool-result-contract.md` 的段号 `0 → 无 → 9 → 10` 重排为连续。
新建 `features/image-context.md`（79 行，补上被 3 篇 features 引用却不存在的那份）。

**顺带修掉两处一直指错的引用**：
- 代码注释里 6 处 `APPENDIX §D.19` 讲超时，D.19 其实是关系决断，超时在 D.21/D.18.1
- `csharp-iron-laws` 原写"Python 不发 `isError` 字段"—— 实际 C# 读的是 `payload["error"]`，不是 `isError`

验证：全量 2222 通过；C# 29 个测试工程全通过；文档 0 断链。

## 2026-11-20 · 仓库清理与文档体系重构

- 删除无关目录：`hw1_jupyterhub/`（17M，**含明文课程账号密码**）、`backup/`（639M）、
  `generated-images/`、`.workbuddy/`（内容先迁出）、`.mine_0913/`、`NUL`、`_unity_probe.log`
- 仓库体积 700M+ → 117M
- 建立五层文档结构：`features/`（现状）/ `reference/`（查表）/ `archive/`（过程）/
  `journal/`（进行中）/ `release/`（发布）
- `docs/` 根目录 23 篇 md 全部归类，根只留 `README.md` + `DEV_RULES.md` + `CHANGELOG.md`
- 删除 `docs/csharp-audit/` 这个错误分层，拆进 `journal/`
- 删除死代码 `pack_release.py` 的 `NEVER_SHIP`（定义了从未被引用）
- 文档精简：`features/team.md` 643→111 行；`tool-result-contract` 541→132 行；
  `context-projection` 602→119 行（细节移入 `reference/`）；
  `archive/2026-09-17-群聊编排/设计定稿.md` 2968→1267 行、`team-experiment-log` 1581→221 行（过程流水精简）
- → [`journal/2026-11-20-仓库清理与文档规范/`](journal/2026-11-20-仓库清理与文档规范/)

## 2026-11-20 · 工具层拆分

- `csharp/tools/ToolExecutor.cs` 6711 行 → 按 Python 的域拆成 10 个文件，主文件只剩 289 行
- 切分依据：跟着 `tools/schemas.py` 的两级划分，不自己发明维度
- → [`journal/2026-11-20-工具层拆分/`](journal/2026-11-20-工具层拆分/)

## 2026-11-19 · 常驻帧回调句柄化 + 事件订阅对称

- **帧回调**：`_tickRegistered` 这类"全进程一次的布尔"全部换成 `FrameTicker` 句柄表。
  真机证据：走 FrameTicker 的键恒 1.00 次/帧，裸注册的从第 3 段世界起恒 **2.00** 次/帧
- 新增 `FrameTickerCore`（纯逻辑 + 单测），`idle` 分三态（`3` / `~3` / `!90`）
- **事件订阅**：`SaveData` / `IntoWorld` / `WorldAddDay` 补上 `Off`（原先只订不退）
- 修 `MapMainContactButton._ticking`（无复位路径，日志里 `mapbtn` 第 3 段世界起消失）
- 新增契约测试：`test_frame_tick_contract.py`、`test_resident_tick_contract.py`、
  `test_game_event_subscription_contract.py`
- → [`journal/2026-11-19-常驻帧回调句柄化/`](journal/2026-11-19-常驻帧回调句柄化/)

## 2026-11-19 · C 端重复实现复核

- 按 10-28 口径复扫 `csharp/`（72,470 行 / 129 个文件）
- **业务判据没有重复**（「判据归核、接线归层」那套在生效）；重复全在基建层
- → [`journal/2026-11-19-C端重复实现复核/`](journal/2026-11-19-C端重复实现复核/)

## 2026-10-28 · C 端代码审查

- 按"各司其职、井井有条"审 `csharp/` 的结构与冗余（67,268 行）
- 判据分三类：A 冗长 / B 混乱 / C 死重
- 核心判断：`state/` 的「事实层 / 纯逻辑核 / 接线层」三分法是全仓最好的结构，但只覆盖 90% 之外的一小块
- → [`journal/2026-10-28-C端代码审查/`](journal/2026-10-28-C端代码审查/)

---

## 更早

`git log` 是完整记录。上面这些之前的工作（09~10 月）没逐条回填 ——
它们的过程详见 [`archive/`](archive/) 里的各功能目录。
