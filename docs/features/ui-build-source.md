# UI 构建源：只有 AB 预制件

> **一句话**：对话/配置/通讯录三个面板的界面，现在**只**由 `Assets/Resources/UI/*.prefab`
> 定义。想改界面就改预制件（用 Unity 编辑器或 Unity MCP），改完重打 AB。
> 那些"用 C# 现搭整棵节点树"的 `Build()` 入口已在 12-14 全部删除。

## 一、为什么要删代码版

历史上同一套 UI 有**两份完整定义**：

| | 代码版 | AB 预制件版 |
|---|---|---|
| 入口 | `ChatUiBuilder.Build()` / `ConfigUiBuilder.Build()` / `ContactUiBuilder.Build()` | `AbChatPanel.CollectRefs()` 等 |
| 建节点 | 运行期 `new GameObject()` 一棵树 | 从 `.prefab` 资产 `Instantiate` |
| 谁在用 | 自测工程 SelfTestBoot（**已不存在**） | 主 mod（唯一实际路径） |

两份定义带来的是**必然的漂移**，而且漂移**不报错**：

- 改一个气泡内边距要动三处 —— 预制件的 LayoutGroup padding、`npc气泡.png.meta` 的
  `spriteBorder`、`ChatWindow.cs` 里的 `BUBBLE_BORDER_NPC_*` 常量。漏一处，视觉不对但无异常。
- 文案要两边同字（`AbConfigPanel.RelabelRow` 改一次，`ConfigUiBuilder` 也得跟着改）。
- `ChatWindowRefs.Window` 这个字段在两套构建里**含义不同**（代码版 = 520×760 的 BG，
  AB 版 = 1200×800 的 BG），同名异义本身就是坑。

`ChatWindow.cs` 里那段注释把动机写得很直白：

> **预制件改动必须重打 AB 才生效** ⇒ 这里按**下限**再兜一道

"改预制件太麻烦，所以在代码里再补一份" —— 这个循环就是全部叠加的源头。
既然现在能用 Unity MCP 直接改预制件资产（`manage_prefabs` / `manage_components`），
就没有理由再保留代码版。

## 二、删了什么，留了什么

**删掉的（12-14）**

| 文件 | 删除内容 |
|---|---|
| `UI/UiComposer.cs` | `Compose()` 全部、`Composed` 类 |
| `UI/ChatUiBuilder.cs` | `Build()` + 只服务它的 6 个私有工厂 |
| `UI/ConfigUiBuilder.cs` | `Build()` + 只服务它的 6 个私有工厂 |
| `UI/ContactUiBuilder.cs` | `Build()` + `BuildContactItem()` |

**留下的（都还被预制体版调用）**

- `ChatUiBuilder`：`MakeSlicedSprite`、`ResolveSharedFont`、`MakeCircleSprite`
  （12-15 起 `MakeNewMsgButton` 也删了：节点迁入 `UIChatAi.prefab` 的 `BG/Scroll/NewMsgBtn`）
- `ConfigUiBuilder`：只剩 `BuildTooltipTemplate()`（`HoverTip` 用）
- `ContactUiBuilder`：`BuildRowRemoveButton` / `RowTimeText` / `BuildTabPill` /
  `LayoutTabsEqually` / `BuildFilterBar` / `BuildFilterChip` / `SetChipSelected` /
  `BuildCatDropdown` / `BuildDropdownRow` / `BuildImportPanel` / `BuildImportRow` /
  `SetImportRowChecked`（调用点全在 `ContactPresenter`）
- `UiComposer.EnsureCoreTypesRegistered()` —— **绝对不能删**，见下

## 三、⛔ 删 UiComposer 前必读：09-17 事故

`UiComposer` 现在只剩 `EnsureCoreTypesRegistered()` 一个方法，它看着像"死代码的残余"，
但它是 `ChatWindow`/`ChatPresenter`/`ConfigPresenter`/`ContactPresenter`/`HoverTip`
五个托管 MonoBehaviour 的**唯一注册入口**。

09-17 曾经把 `Compose` 当死代码、连它的调用点一起删，结果是：

```
没人注册这五个类型
  ⇒ GetComponent<ContactPresenter>() 的泛型静态构造抛 TypeInitializationException
  ⇒ CLR 缓存该失败 ⇒ 该 T 在本次进程内永久不可用
  ⇒ 传音簿/对话窗全灭
  ⇒ 回滚代码绕过 UIMgr 直接 Destroy ⇒ 登记项泄漏
  ⇒ 世界输入被门控（人物动不了、UI 打不开）
```

两个直接调用点，覆盖全部四条创建路径：

- `ModMain.Init` 第 5 段（初始化期注册）
- `AbPanelPreflight.Check<T>()` 第 ② 步 —— 三个 AB 面板（Chat/Config/Contact）
  全部经它创建，所以这一处同时兜住三条路径

详见 `docs/archive/2026-09-17-群聊编排/设计定稿.md` §13.4。

## 四、界面现在怎么改

**改布局/加节点** → Unity 编辑器直接改预制件，或用 MCP：

```
manage_prefabs  action=modify_contents  prefab_path=Assets/Resources/UI/UIChatAi.prefab
manage_components action=set_property  component_type=VerticalLayoutGroup
manage_asset    action=modify（改 .meta 的 spriteBorder 等）
```

**运行期必须现造的节点**（预制件里刻意没有的）仍在 C# 里造，这类是合理的，不是叠加：

| 节点 | 谁造 | 为什么不在预制件里 |
|---|---|---|
| 通讯录行内 ✕ / 时间戳 / 分类下拉 / 导入面板 | `ContactUiBuilder.*` | 按数据动态生成，数量不定 |
| 须知面板的卡片内容（段落卡/条目卡/版本头/键帽） | `NoticeCards.*` | 按 `NoticeContentCore` 数据动态生成；12-15 从 `NoticePanel.cs` 拆出 |

> 12-15：「↓ 新消息」浮动钮、工具侧边栏整棵树与目录行、修改压缩纪要面板、@ 候选浮层、
> 图片附件预览条、须知钮、内心思量/压缩纪要折叠行**全部迁入 `UIChatAi.prefab`**
> （脚本 `scripts/dev/prefab_patch_chat_components.py`，889 号段）。C# 只做绑定与逻辑：
> `ChatWindowRefs` 加字段、`AbChatPanel.CollectRefs` 取节点、`ToolPanel.Bind` /
> `CompactEditPanel.Bind` / `MentionPickPanel.EnsureBuilt` / `ImageAttachPreview.Bind` /
> `NoticeButton.EnsureChatButton` / `ChatTemplates.Bind` 取预制件节点并克隆模板行。
> 契约测试 `tests/test_chat_components_contract.py` 钉住这条分工。

## 五、NoticePanel 已改造成真预制件（12-14）

`NoticePanel` 原来走的是"运行期 `BuildTemplate()` 现搭一棵树 → `ModAbRes.PutRuntimePrefab`
塞进 `g.res.allRes`"的伪预制件路径（1235 行文件里的一大半）。12-14 已在 Unity 里
用 MCP 搭出真正的 `Assets/Resources/UI/UINoticeAi.prefab`（19 个节点：Dim / Window /
标题栏 / 页签三件套 / Scroll-Viewport-Content / 页脚），并：

- 删除 `BuildTemplate` / `TryLoadPaperSprite` / `BuildTitleBar` / `BuildTabs` / `MakeTab` /
  `BuildScroll` / `BuildFooter` / `NewButton` 一族（约 250 行）；
- `EnsureResident` 改走 `ModAbRes.EnsureInjected(PrefabKey)`（读档/切场景后资源表会重建，
  每次 OpenUI 前确认一次）；`ModAbRes.UiPrefabs` 加入 `UINoticeAi`；
- 打包：`ABBuildRunner` 新增 `ab/ui/uinoticeai.ab`（prefab + `panel_bg.png.png` 同包，
  自包含零依赖）。底图从 chat 包挪到 notice 包——**同一张图只能属于一个 bundle**；
  12-15 底图换成 `Assets/art/notice_bg.png`（去掉四角墨云纹的干净宣纸，避免压住标题/页签/✕/页脚）；
- 文案仍在 `NoticeContentCore`：`UpdateTabVisual` 每次刷新时把页签文案 / 版本号
  写进 `TabGuide` / `TabUpdates` / `VersionLabel`，预制件里的字只是占位；
- 卡片内容（段落卡 / 条目卡 / 版本头 / 键帽）抽出到 `csharp/UI/NoticeCards.cs`，仍运行期生成——
  它们按数据量动态建，属第四节的合法现造节点；面板调 `NoticeCards.Fill(r.Content, tab, _renderSeenSeq)`；
- 编辑器预览：`Assets/Editor/UiPreview/`（`UiPrefabPreview.cs` + UI 真源副本）提供菜单
  「游戏工具/预览/渲染须知两页 / 渲染须知更新公告」，用真实 `NoticeCards.Fill` 渲染有内容的两页到
  `Assets/Screenshots/`；改过 `csharp/UI/` 后跑 `python3 scripts/dev/sync_ui_preview.py` 同步副本；
- 契约测试同步改写：`test_notice_panel_contract.py` 中 7 条针对 `BuildTemplate` 的断言
  改为对 `UINoticeAi.prefab` 的断言（无 Canvas 三件套 / 根激活 Dim+Window 关闭 /
  layer 全 5 / 透明点击区 α=1/255 且 Transition=None / Scroll 有 Image+RectMask2D /
  ScrollRect 引用指向真实节点 / 底图引用了 notice_bg 精灵 / 预制件登记进 runner）。

## 六、重打 AB

见 `docs/release/rebuild-ab-checklist.md`。要点：

- MCP 触发：`execute_menu_item` → `游戏工具/更新/更新AB(自包含)`
- **判据是 hash 不是时间戳**（AB 构建内容寻址，预构件没变时跳过重写，mtime 不变属正常）
- `ABBuildRunner` 的四个 bundle 名**必须全小写**（Unity 会把 `assetBundleName` 转小写存
  `.meta`，大写常量永远匹配不上索引）

## 七、相关契约测试

删除代码版后，7 个测试文件里"代码版 vs AB 版一致性"的断言随之退役
（`ConfigUiBuilder.Build()` 已不存在，漂移的另一方没有了）。
它们改成 `pytest.skip(...)` + docstring 说明原因，而不是静默删除 ——
保留占位是为了让后来者知道"这里曾经防的是什么"。

仍然有效、必须保持绿的断言：

- `test_ab_panel_relabels_the_two_reworked_rows` —— 文案唯一真相在 `AbConfigPanel`
- `test_ab_panel_collects_reasoning_row_as_optional`
- `test_ab_panel_finds_the_row_and_treats_it_as_optional`
- `test_diagnostics_are_wired` —— `NoticePanel`/`ToolPanel`/`CompactEditPanel` 建完树要自检
