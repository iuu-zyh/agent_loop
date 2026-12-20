# 须知面板改真预制件（UINoticeAi.prefab）

> 2026-12-14 · Phase 1 of 「UI 全部预制件化」 · 状态：**已改完并部署，待实机验证**

## 做了什么

用 Unity MCP（`http://127.0.0.1:8090/mcp`）在 Unity 2020.3.9f1 里搭出
`Assets/Resources/UI/UINoticeAi.prefab`（19 节点），删除 `NoticePanel.cs` 里
「运行期 `BuildTemplate()` 现搭树」那一族 ~250 行，改走 AB 预制件加载。

## 预制件节点树（与旧 BuildTemplate 逐项对齐）

```
UINoticeAi (root, active, 720×640, layer 5, 无 Canvas 三件套)
├─ Dim         stretched, Image #000 a=.45, raycast
└─ Window      720×640 居中, Image sprite=panel_bg.png.png, inactive
   ├─ TitleLabel     (32,0) 120×52 「须知」20 bold 墨色
   ├─ VersionLabel   (90,0) 120×52 「v1.2.4」12 弱墨
   ├─ CloseBtn       (右上 -8,0) 44×52, Image a=1/255, Button None, Label「✕」16
   ├─ TabGuide       (32,-52) 96×34 「使用须知」15 bold
   ├─ TabGuideHit    (28,-52) 104×34, a=1/255, Button None
   ├─ TabGuideLine   (32,-83) 56×3 青瓷
   ├─ TabUpdates     (140,-52) …
   ├─ TabUpdatesHit  (136,-52) …
   ├─ TabUpdatesLine (140,-83) …
   ├─ TabLine        (0,-86) stretched-64×1 发丝线
   ├─ Scroll         stretched offsets (32,48)/(-32,-96), Image a=1/255, ScrollRect
   │  └─ Viewport    stretched, RectMask2D
   │     └─ Content  top-stretch, VLG(spacing10,pad 0/10/2/10)+CSF, 无 CanvasRenderer
   ├─ FooterLeft     左半底 (32,8)-(0,32) 12 弱墨
   └─ FooterRight    右半底 (0,8)-(-32,32) 12 弱墨
```

MCP 调用序列：`manage_gameobject create` ×19 → `manage_components set_property` 逐个设
RectTransform/Text/Image/Button/ScrollRect(VLG/CSF) → `manage_gameobject modify set_active=false`
（Dim/Window）→ `manage_prefabs create_from_gameobject`。

## C# 改动

- `csharp/UI/NoticePanel.cs`：删 `BuildTemplate`/`TryLoadPaperSprite`/`BuildTitleBar`/`BuildTabs`/
  `MakeTab`/`BuildScroll`/`BuildFooter`/`NewButton` 与 8 个死常量；`EnsureResident` 改
  `ModAbRes.EnsureInjected(PrefabKey)`；`NoticeRefs` 加 `VersionLabel`，`UpdateTabVisual`
  从 `NoticeContentCore` 写回页签文案/版本号；装配后 `UiKit.AuditSoon(..., "Notice")`。
- `csharp/app/ModAbRes.cs`：`UiPrefabs` 加 `UINoticeAi`；删已无调用方的
  `PutRuntimePrefab`/`LoadFirstSprite`（98 行）。
- `ABBuildRunner.cs`（AB 工程）：新增 `NoticePrefabPath`/`NoticeBundle=ab/ui/uinoticeai.ab`，
  `panel_bg.png.png` 从 ChatBundle 改挂 NoticeBundle（同一张图只能属于一个 bundle）。
  预期集合/校验循环从 3 个 bundle 扩到 4 个。

## 测试改写

`tests/test_notice_panel_contract.py` 中 7 条引用已删方法的断言改为对
`UINoticeAi.prefab` 的真实断言（复用 `prefab_patch_contact_groups.Prefab` 解析器）：
- `test_paper_sprite_bundle_name_matches_deployed_file` → Window.Image 引用 panel_bg guid + 部署有 `uinoticeai.ab`
- `test_dim_mask_lives_inside_the_instance_so_it_closes_with_it` → Dim/Window 是根的直接子节点
- `test_template_has_no_canvas_and_keeps_children_off` → 无 Canvas 三件套/根活子关/layer 全 5
- `test_transparent_hit_areas_are_almost_transparent_not_zero` → 4 个透明点击区 α≈1/255 + 3 个 Button None
- `test_runtime_prefab_injection_is_the_non_ab_path` → 改 `test_notice_uses_ab_prefab_not_runtime_template`
- `test_panel_has_scroll_hit_target` → Scroll Image raycast + ScrollRect 引用有效 + Viewport RectMask2D
- 删 `test_every_node_gets_the_ui_layer_before_the_template_is_done`（并入预制件层检查）

## 验证

| 项 | 结果 |
|---|---|
| Unity MCP 建树/存预制件 | ✓ 19 节点，层全 5 |
| C# Debug/Release | ✓ 0 错 |
| AB 重打（MCP 菜单） | ✓ 4 bundle，依赖数全 0，`uinoticeai.ab` hash `9e5b6a2e…` |
| 三处部署 md5 | ✓ 一致（`uinoticeai.ab` `4908bc31…`） |
| 契约测试 | ✓ `test_notice_panel_contract.py` 35 passed；相邻 5 文件全绿 |
| 实机 | ✗ 未验证（需重启游戏看须知面板打开/滚动/页签/关闭） |

## 视觉核对（12-15，MCP 截图）

Unity 里「场景视图」的 `manage_scene screenshot`（`capture_source=scene_view`）只画 UGUI 的
RectTransform 线框，**不渲染 Screen Space Overlay 的 Image/Text**——因为 Scene View 是 3D 透视，
overlay 画布不参与场景渲染。换了三步才拿到真图：

1. `manage_prefabs open_prefab_stage` 打开预制件 → 场景里出现 `Canvas (Environment)/UINoticeAi`；
2. 写了个临时 Editor 脚本 `Assets/Editor/UiPrefabPreview.cs`（菜单
   `游戏工具/预览/渲染 UINoticeAi`）：把预制件实例化到 **Screen Space - Camera** 的临时
   Canvas（相机 cullingMask = UI 层，正交），`cam.Render()` 到 RenderTexture 存 PNG
   `Assets/Screenshots/UINoticeAi_render.png`。没保存任何预制件或场景改动，用完可删；
3. 读图核对。

![UINoticeAi 渲染图](img/UINoticeAi_render.png)

**核对结论（与旧 `BuildTemplate` 逐项比）**：
- 宣纸底图（Simple，panel_bg.png.png）、标题「须知」20 Bold 墨色、版本号 `v1.2.5` 12 弱墨、
  两个页签 Bold 15、青瓷下划线 56×3、发丝线、右上 ✕ 16 弱墨——位置/字号/颜色/对齐都与旧版一致；
- 透明点击区（α=1/255）在渲染里确实不可见（符合设计）；
- 内容区与页脚空白（内容在运行期按数据建，预制件里本就空），页脚文字是运行期 `UpdateFooter` 填的；
- ⚠ 视觉观察：`panel_bg` 四个角有墨色云纹角饰，标题/页签/✕ 落在角饰上有点花，**但旧版
  用的就是同一张底图**（`TryLoadPaperSprite` 取 `panel_bg.png.png`），位置也一致 ⇒ 不是本次
  回归。若想避让，属于主题级美术调整，不在本次「预制件化」范围。
- ⚠ 期间踩到一次坑：在预制件隔离模式里为了截图把 Dim/Window 临时 SetActive(true)，
  Unity 的「自动保存」把它们写回了预制件。已重新打开 isolate 模式、把两者设回关闭并
  `save_prefab_stage`，文件恢复到 **46192 B**、根 active、Dim/Window inactive、19 层
  全 5，`test_notice_panel_contract.py` 35 条全绿。**以后临时改预制件前先关自动保存或
  别 save-stage。**

另：为拿到截图补回了 `manage_camera` 的截图入口（服务端 10.3.0 把截图挪到了这个工具，
而 2020.3 裁剪时把 ManageCamera 删了）——见
`Packages/com.coplaydev.unity-mcp/UNITY_2020.3_BACKPORT.md` §七。

## 12-15 优化：干净底图 + 卡片拆分 + 多状态渲染

**问题**：渲染图显示 `panel_bg` 四角墨云纹压在标题/版本号/页签/✕/页脚/「新」标签上，
文字被遮得看不清；预制件内容区为空，看不出有内容时的排版。

**底图**：`Assets/art/notice_bg.png`（1448×1086，guid `3912e8598c144eceab61c9943cc74912`）——
从 `panel_bg.png.png` 复制、用纸纹重绘掉四角云纹（TL/TR/BL/BR 四块矩形 + 34px 羽化），
保留双线外框与纸纹。`UINoticeAi.prefab` 的 Window.Image 改引用它；
`panel_bg.png.png.meta` 的 bundle 名清空；`ABBuildRunner` 改登记 `NoticeBgPath`。

**卡片代码**：`csharp/UI/NoticeCards.cs`（318 行）承载全部卡片版面与生成逻辑，
`NoticePanel.cs` 只负责面板生命周期、页签与页脚（1235 → 657 行）。
拆分让 AB 工程里的编辑器预览可以编译同一份真代码（`Assets/Editor/UiPreview/` 下是副本，
用 `scripts/dev/sync_ui_preview.py` 同步）。

**真实内容渲染**：菜单「游戏工具/预览/渲染须知两页」与「渲染须知更新公告」把预制件实例化到
Screen Space - Camera 的临时 Canvas，调 `NoticeCards.Fill` 填真实数据后渲染到
`Assets/Screenshots/UINoticeAi_guide.png`、`UINoticeAi_updates.png`。

| 使用须知（有内容） | 更新公告（有内容） |
|---|---|
| ![guide](img/UINoticeAi_guide.png) | ![updates](img/UINoticeAi_updates.png) |

核对结论：
- 新底图无角饰，标题/页签/✕/页脚/「新」标签清晰可读；
- 使用须知页：段落卡（青瓷竖条 + 标题 + 正文）、多段正文分段正常；
- 更新公告页：版本头（更新时间/作者/「新」标签）+ 编号条目卡排版正常；
- 已知小瑕疵：卡片外壳是 12×12 透明圆角九宫格双线性放大，卡片四角有灰白过渡斑
  （不影响阅读，属皮肤细节，暂不处理）；
- 页签切换、滚动到键帽一节 / 长公告尾部等状态本轮未单独出图。

**AB 重打与部署**：4 bundle、依赖数 0、`uinoticeai.ab` hash `441c5134…`，
manifest Assets = prefab + `Assets/art/notice_bg.png`；三处部署 md5 一致（`3cce3136…`），
Release DLL 已部署。仍待实机验证。
