# 对话窗组件迁入预制件（UIChatAi.prefab）

> 2026-12-15 · 「UI 全部预制件化」第 2 步 · 状态：**已改完并部署，待实机验证**

## 做了什么

对话窗原来有一批节点是 C# 在 `Init` / `Show` 里运行期现搭的：

| 节点 | 旧实现 | 现在 |
|---|---|---|
| 右侧「可做的事」整棵面板 + 顶栏「工具」钮 | `ToolPanel.Build/MakeToolButton/BuildHead/BuildScroll/MakeRow` | `BG/ToolSidePanel` + `BG/ToolBtn`（预制件），`ToolPanel.Bind` |
| 左侧「修改压缩纪要」面板 + 多行输入框 | `CompactEditPanel.Build/CloneInput/MakeInputFromScratch` | `BG/CompactEditPanel` + `Field/EditInput`（预制件），`CompactEditPanel.Bind` |
| 顶栏「须知」钮 | `NoticeButton.EnsureChatButton` 克隆 ConfigBtn | `BG/NoticeBtn`（预制件），`EnsureChatButton` 只绑定 |
| 群聊 @ 候选浮层 | `MentionPickPanel.EnsureBuilt` 现搭 VLG/CSF/Row | `BG/Input/MentionPick` + `Row` 模板（预制件） |
| 图片附件预览条 | `ImageAttachPreview.Sync` 现搭 Thumb/Border/Photo/Remove | `BG/Input/AttachPreview` + `Thumb` 模板（预制件） |
| 「↓ N条新消息」浮钮 | `ChatUiBuilder.MakeNewMsgButton` | `BG/Scroll/NewMsgBtn`（预制件） |
| 内心思量 / 压缩纪要折叠行 | `ThinkGroup` / `SummaryGroup` `new GameObject` 现搭 | `BG/Templates/ThinkGroup` / `SummaryGroup`（预制件模板） |

### 预制件节点树（新增部分，889 号段，+234 对象 / 文档 264 → 498）

```
BG
├─ NoticeBtn            顶栏「须知」钮（克隆 CompactBtn，x=-321.8）
├─ ToolBtn              顶栏「工具」钮（x=-249.8）
├─ ToolSidePanel        300 宽，顶边 760（a(1,0)-(1,1)），Image Sliced
│  ├─ Head/Title「可做的事」+ Close ✕
│  ├─ Scroll            Image α=1/255 吃射线 + ScrollRect（Clamped/30/自动隐藏滚动条）
│  │  ├─ Viewport       满铺（右侧让 16px）+ RectMask2D
│  │  │  └─ Content     顶部拉伸 + VLG(6, pad 0/0/2/8) + CSF(V)
│  │  └─ Scrollbar Vertical / Sliding Area / Handle
│  └─ Templates (inactive)
│     ├─ Row            Image RowBg + Button + LE(54)；Title / Sub / FillMark(3×32, 隐藏)
│     └─ Group          Text 13 bold + LE(30)
├─ CompactEditPanel     600×760 左上锚、Image Sliced
│  ├─ Head/Title「修改压缩纪要」+ Close ✕
│  ├─ Field             a(0,0)-(1,1) 四边拉伸、左右 16 上下 60/92 + RectMask2D
│  │  └─ EditInput      克隆 ChatInput：Image + InputField（MultiLineNewline / 20000 字）
│  │     ├─ Text        UpperLeft / Wrap / Overflow / 富文本关
│  │     └─ Placeholder「在这里修改压缩纪要的正文……」
│  ├─ Status            Text 13
│  └─ Send              120×40 蓝底 + Label「发送」
├─ Scroll/NewMsgBtn     滚动区底部居中 150×30（出厂隐藏）+ Label「↓ 新消息」
├─ Input/MentionPick    Image + VLG + CSF（出厂隐藏）
│  └─ Row               模板：Image α0 + Button(None) + LE(34) + Label 15
├─ Input/AttachPreview  隐藏，LayoutElement.ignoreLayout=1，pos y=154
│  └─ Thumb             72×72：Border(3px) / Photo(RawImage) / Remove(19×19 ✕)
└─ Templates
   ├─ ThinkGroup        Image(0,0,0,0.1)+Button+VLG+CSF；Header(14 bold) / Body(隐藏, 1.35)
   └─ SummaryGroup      Image(0.3,0.4,0.62,0.12)+VLG+CSF（根**无** Button）
      ├─ HeadRow        HLG(6)+LE(24)：Title(Image α0.002+Button 展开) / EditBtn(「修改」56×24)
      └─ Body           隐藏, 14, 1.35
```

生成脚本：`scripts/dev/prefab_patch_chat_components.py`（幂等；先验 889 号段为空再分配；
自带 `verify()` 检查路径/几何/组件；原地改先写 `.bak_chatcomps` 备份）。

## C# 改动

- `ChatWindowRefs`：新增 23 个字段（ToolPanel*/CompactEdit*/NewMsg*/Mention*/Attach*/Think/Summary）。
- `AbChatPanel.CollectRefs`：按路径取全部新节点；`AssembleResident` 的可选节点清单补打新节点。
- `ToolPanel`：`Build` → `Bind(ChatWindowRefs, onClick)`；行/分组由 `TemplateUtils.Instantiate`
  克隆 `Templates/Row`、`Templates/Group`；删除面板/按钮/滚动区的建树代码（651 → 370 行）。
  保留僵尸守卫 `Alive`、目录缓存 `_data` 重画、`ResetForWorld` 清引用。
- `CompactEditPanel`：`Build` → `Bind(ChatWindowRefs, onSubmit)`；删除 `CloneInput` /
  `MakeInputFromScratch` / 建树代码（753 → 470 行）；滚动/遮罩/几何日志逻辑保留；
  `CompactEditScrollDriver` 仍按需注册。
- `MentionPickPanel.EnsureBuilt`：不再 `new GameObject`，改为在 `anchor.parent` 下找
  `MentionPick` 预制件节点 + `Row` 模板；`Dispose` 只清克隆行/隐藏节点，不销毁预制件根。
- `ImageAttachPreview.Sync`：绑定 `AttachPreview`/`Thumb` 模板，克隆格子贴纹理；`Hide`
  只销毁克隆格子与纹理并隐藏根。
- `NoticeButton.EnsureChatButton`：绑定 `BG/NoticeBtn`，不再克隆 ConfigBtn（设置窗那枚
  `EnsureConfigButton` 仍在运行期克隆 —— `UIConfigAi.prefab` 尚未加节点）。
- `ChatItemViews`：新增 `ChatTemplates`（由 `ChatWindow.Init` 绑定模板）；`ThinkGroup` /
  `SummaryGroup` 从模板实例化，构造函数签名不变。
- `ChatWindow`：`Init` 只做 `ToolPanel.Bind` / `CompactEditPanel.Bind` / `ChatTemplates.Bind` /
  `ImageAttachPreview.Bind` / `NoticeButton.EnsureChatButton` 与 `NewMsgBtn` 绑定；
  `RefreshNewMsgBadge` 直接用 `_r.NewMsgButton`；删除 `ChatUiBuilder.MakeNewMsgButton`。

## 验证

| 项 | 结果 |
|---|---|
| 补丁脚本幂等 + verify | ✓ 二次运行"无变化（已是目标态）" |
| Unity 刷新（MCP `refresh_unity` force/all/request） | ✓ 0 error，预制件正常加载 |
| C# Release | ✓ 0 错 0 警告 |
| AB 重打（MCP 菜单） | ✓ 4 bundle、依赖数 0，`uichatai.ab` md5 `a6882ebc…` |
| 三处部署 md5 | ✓ 一致（`uichatai.ab` `a6882ebc…`） |
| DLL 部署 | ✓ Release `MOD_Jgmg5L.dll` md5 `dfc12cee…` |
| 新增契约测试 | ✓ `test_chat_components_contract.py` 45 passed |
| 受影响契约测试 | ✓ 244 passed（工具侧边栏/压缩/补全/新消息/对话窗/须知/UI Kit/帧队列/折叠/富文本） |
| C# 单测 | ✓ 全部通过（`run_csharp_tests.py --quiet`） |
| 全量 pytest | ✓ 2565 passed, 4 skipped（`test_team_tool_contract.py::test_dialog_shell_exists_for_every_window_id` 为已知旧失败，已排除） |
| 实机 | ✗ 未验证（重启游戏后检查：工具侧边栏/须知钮/编辑面板/新消息钮/@ 候选/图片预览/思考与纪要折叠行） |

## 已知遗留

- `UIConfigAi.prefab` 的「须知」钮仍运行期克隆 `BG/Title/CloseBtn`（下一步可迁入）。
- `ChatWindow.EnsureOverlay`（删除模式选中遮罩）与 `StepGroup` 内部行（`Part`/`Line`/`Result`）
  仍运行期生成 —— 前者有模板 `SelectOverlay` 时优先用模板；后者按工具结果条数动态建，
  属"按数据动态生成"的合法现造节点。
- 预制件里的 Text 沿用资产既有内置字体（与 UIChatAi 其它文本一致）；运行期新建的节点
  （目录行文本是模板克隆，字体随模板）不再单独 `ResolveSharedFont`。

## 视觉核对（12-15，MCP 预览渲染）

新增编辑器预览 `Assets/Editor/UiPreview/UiChatPrefabPreview.cs`（菜单
「游戏工具/预览/渲染对话窗-工具侧边栏 / 编辑面板 / 全貌」）：把 `UIChatAi.prefab` 实例化到
Screen Space - Camera 临时 Canvas，点亮要看的组件、克隆若干 `Row` 模板行填真实文案，
渲染到 `Assets/Screenshots/UIChatAi_*.png`。不保存任何资产/场景改动。

| 工具侧边栏 | 修改压缩纪要 |
|---|---|
| ![tool](img/UIChatAi_ToolPanel.png) | ![edit](img/UIChatAi_EditPanel.png) |

核对结论：
- 工具侧边栏：300 宽贴右、顶边 760、底板九宫格与 BG 一致；「可做的事」标题 18 粗 +
  右上 ✕；分组标题与行卡片（主标题 17 + 小字 11）排版正常；行间距/内缩与旧代码版一致；
  滚动条自动隐藏、滚到内容外仍有位置。⚠️ 预览里 `fill` 型行的左侧 3px 竖条较淡
  （RowBgDim 0.90 底 RowBg 0.948），与旧版同一组色值，非本次回归。
- 修改压缩纪要：600 宽贴左、顶边 760；标题 + ✕；Field 内多行正文从左上开始排版、换行正确、
  下方贴住状态行与「发送」钮（不遮挡）；状态行绿色成功提示；按钮 120×40 蓝底白字。
- 顶栏：须知(-321.8)/工具(-249.8)/压缩/删除/设置/✕ 六颗同排 64 宽间距 8px，无重叠。
