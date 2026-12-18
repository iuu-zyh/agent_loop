# -*- coding: utf-8 -*-
"""对话窗「组件进预制件、代码只管逻辑」契约（12-15 批次）。

背景：对话窗原来有一批节点由 C# 在 `Init`/`Show` 里运行期现搭
（ToolPanel / CompactEditPanel / NoticeButton / MentionPickPanel / ImageAttachPreview /
ChatUiBuilder.MakeNewMsgButton / ThinkGroup / SummaryGroup）。
结果「UI 长什么样」散在代码里，预制件里看不见，改配色/尺寸要改代码重编译 ——
与 NoticePanel 刚做完的「预制件是唯一外观真源」不一致。

本文件钉三层：
  A. 预制件侧：节点齐全、出厂隐藏（仅群聊/运行期才点亮）、关键几何与组件类型正确；
  B. 补丁脚本：幂等 + 自带 verify；
  C. C# 侧：`AbChatPanel.CollectRefs` 把节点交给 `ChatWindowRefs`；各面板只绑定不现搭树。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CS = ROOT / "csharp"
UI = CS / "UI"
AB_PROJECT = Path("/mnt/e/SteamLibrary/steamapps/common/鬼谷八荒/Mod/modfQA/资源修改教程/ResBuildABProject")
PREFAB = AB_PROJECT / "Assets" / "Resources" / "UI" / "UIChatAi.prefab"
SCRIPT = ROOT / "scripts" / "dev" / "prefab_patch_chat_components.py"

GUID_IMAGE = "fe87c0e1cc204ed48ad3b37840f39efc"
GUID_BUTTON = "4e29b1a8efbd4b44bb3f3716e73f07ff"
GUID_INPUT = "d199490a83bb2b844b9695cbf13b01ef"
GUID_MASK = "31a19414c41e5ae4aae2af33fee712f6"  # stencil Mask
GUID_RECTMASK = "3312d7739989d2b4e91e6319e9a96d76"
GUID_SCROLLRECT = "1aa08ab6e0800fa44ae55d278d1423e3"
GUID_RAW = "1344c3c82d62a2a41a3576d8abb8e3ea"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _mod():
    dev = str(ROOT / "scripts" / "dev")
    if dev not in sys.path:
        sys.path.insert(0, dev)
    import prefab_patch_contact_groups as M
    return M


def _pf():
    if not PREFAB.is_file():
        pytest.skip("AB 打包工程不在这台机器上")
    M = _mod()
    return M.Prefab(_read(PREFAB))


def _go_at(pf, path: str):
    parts = [s for s in path.strip("/").split("/") if s]
    go = pf.find_go(parts[0])
    assert go, "找不到节点 %s" % parts[0]
    for seg in parts[1:]:
        go = pf.child_go_named(go, seg)
        assert go, "路径 %s 在 %s 处断了" % (path, seg)
    return go


def _has_comp(pf, go_fid, guid):
    for c in re.findall(r"component: \{fileID: (\d+)\}", pf.doc[go_fid]):
        if guid in pf.doc[c]:
            return True
    return False


def _comp_with(pf, go_fid, guid):
    for c in re.findall(r"component: \{fileID: (\d+)\}", pf.doc[go_fid]):
        if guid in pf.doc[c]:
            return c
    return None


# ══════════════════════════════════════════════════════════════════
# A. 预制件节点齐全 & 出厂隐藏
# ══════════════════════════════════════════════════════════════════

NEW_PATHS = [
    "BG/NoticeBtn", "BG/NoticeBtn/Label",
    "BG/ToolBtn", "BG/ToolBtn/Label",
    "BG/ToolSidePanel",
    "BG/ToolSidePanel/Head/Title", "BG/ToolSidePanel/Head/Close",
    "BG/ToolSidePanel/Scroll",
    "BG/ToolSidePanel/Scroll/Viewport/Content",
    "BG/ToolSidePanel/Scroll/Scrollbar Vertical",
    "BG/ToolSidePanel/Templates/Row",
    "BG/ToolSidePanel/Templates/Row/Title",
    "BG/ToolSidePanel/Templates/Row/Sub",
    "BG/ToolSidePanel/Templates/Row/FillMark",
    "BG/ToolSidePanel/Templates/Group",
    "BG/CompactEditPanel",
    "BG/CompactEditPanel/Head/Title", "BG/CompactEditPanel/Head/Close",
    "BG/CompactEditPanel/Field/EditInput",
    "BG/CompactEditPanel/Field/EditInput/Text",
    "BG/CompactEditPanel/Field/EditInput/Placeholder",
    "BG/CompactEditPanel/Status", "BG/CompactEditPanel/Send/Label",
    "BG/Scroll/NewMsgBtn/Label",
    "BG/Input/MentionPick", "BG/Input/MentionPick/Row/Label",
    "BG/Input/AttachPreview/Thumb/Border",
    "BG/Input/AttachPreview/Thumb/Photo",
    "BG/Input/AttachPreview/Thumb/Remove/Label",
    "BG/Templates/ThinkGroup/Header", "BG/Templates/ThinkGroup/Body",
    "BG/Templates/SummaryGroup/HeadRow/Title/Label",
    "BG/Templates/SummaryGroup/HeadRow/EditBtn/Label",
    "BG/Templates/SummaryGroup/Body",
]


@pytest.mark.parametrize("path", NEW_PATHS)
def test_every_migrated_node_exists(path):
    pf = _pf()
    go = _go_at(pf, path)
    assert pf.path_of(go) == "/UIChatAi/" + path


def test_migrated_nodes_are_hidden_by_default():
    """出厂隐藏：单聊窗在 C# 显隐逻辑跑之前看起来与迁移前一致。

    例外：面板/按钮里的内部子节点（Head/Title/Close/Field/Status/Send/Label 等）
    是随根显隐的，本身出厂 active=1；这里只钉**入口节点与模板根**。
    """
    pf = _pf()
    hidden = [
        "BG/NoticeBtn", "BG/ToolBtn",
        "BG/ToolSidePanel",
        "BG/ToolSidePanel/Templates",
        "BG/ToolSidePanel/Templates/Row",
        "BG/ToolSidePanel/Templates/Group",
        "BG/ToolSidePanel/Templates/Row/FillMark",
        "BG/CompactEditPanel",
        "BG/Scroll/NewMsgBtn",
        "BG/Input/MentionPick",
        "BG/Input/MentionPick/Row",
        "BG/Input/AttachPreview",
        "BG/Input/AttachPreview/Thumb",
        "BG/Templates/ThinkGroup",
        "BG/Templates/ThinkGroup/Body",
        "BG/Templates/SummaryGroup",
        "BG/Templates/SummaryGroup/Body",
    ]
    for p in hidden:
        assert pf.field(_go_at(pf, p), "m_IsActive") == "0", "%s 出厂应隐藏" % p


def test_top_bar_buttons_geometry_and_label():
    pf = _pf()
    for name, x, text in (("NoticeBtn", -321.8, "须知"), ("ToolBtn", -249.8, "工具")):
        go = _go_at(pf, "BG/" + name)
        rt = pf.rt_of_go(go)
        assert pf.field(rt, "m_AnchoredPosition") == "{x: %g, y: -20}" % x, name
        assert pf.field(rt, "m_SizeDelta") == "{x: 64, y: 40}", name
        assert pf.field(rt, "m_Pivot") == "{x: 1, y: 0.5}", name
        assert _has_comp(pf, go, GUID_BUTTON), "%s 没有 Button" % name
        lbl = _go_at(pf, "BG/%s/Label" % name)
        t = _mod().find_text_comp(pf, lbl)
        assert pf.field(t, "m_Text") == _mod().yaml_str(text)


def test_tool_panel_layout_and_scroll_contract():
    pf = _pf()
    panel = _go_at(pf, "BG/ToolSidePanel")
    rt = pf.rt_of_go(panel)
    assert pf.field(rt, "m_AnchorMin") == "{x: 1, y: 0}" and pf.field(rt, "m_AnchorMax") == "{x: 1, y: 1}"
    assert pf.field(rt, "m_AnchoredPosition") == "{x: 0, y: -40}", "顶边应停在 760"
    assert pf.field(rt, "m_SizeDelta") == "{x: 300, y: -40}", "宽 300 / 上下拉伸让出 40"
    assert _has_comp(pf, panel, GUID_IMAGE)
    scroll = _go_at(pf, "BG/ToolSidePanel/Scroll")
    assert _has_comp(pf, scroll, GUID_SCROLLRECT), "Scroll 缺 ScrollRect"
    assert _has_comp(pf, scroll, GUID_BUTTON) is False
    vp = _go_at(pf, "BG/ToolSidePanel/Scroll/Viewport")
    assert _has_comp(pf, vp, GUID_RECTMASK), "工具视口缺真正的 RectMask2D"
    assert not _has_comp(pf, vp, GUID_MASK), "工具视口不能依赖相机模板缓冲"
    viewport_img = _comp_with(pf, vp, GUID_IMAGE)
    assert pf.field(viewport_img, "m_Color") == "{r: 1, g: 1, b: 1, a: 0}"
    for suffix in ("Row", "Row/Title", "Row/Sub", "Row/FillMark", "Group"):
        go = _go_at(pf, "BG/ToolSidePanel/Templates/" + suffix)
        graphic = _comp_with(pf, go, GUID_IMAGE) or _comp_with(pf, go, "5f7201a12d95ffc409449d95f23cf332")
        assert graphic and pf.field(graphic, "m_Maskable") == "1", f"{suffix} 会绕过视口裁剪"
    assert _has_comp(pf, _go_at(pf, "BG/ToolSidePanel/Scroll/Viewport/Content"), "59f8146938fff824cb5fd77236b75775"), \
        "Content 缺 VerticalLayoutGroup"
    assert _has_comp(pf, _go_at(pf, "BG/ToolSidePanel/Scroll/Viewport/Content"), "3245ec927659c4140ac4f8d17403cc18"), \
        "Content 缺 ContentSizeFitter"


def test_compact_edit_input_is_multiline_with_limit():
    pf = _pf()
    inp_go = _go_at(pf, "BG/CompactEditPanel/Field/EditInput")
    comp = _comp_with(pf, inp_go, GUID_INPUT)
    assert comp, "EditInput 不是 InputField"
    assert pf.field(comp, "m_LineType") == "2", "必须是 MultiLineNewline（回车换行不提交）"
    assert pf.field(comp, "m_CharacterLimit") == "20000", "字数上限要与 compaction/summary.py 一致"
    field = _go_at(pf, "BG/CompactEditPanel/Field")
    assert _has_comp(pf, field, GUID_MASK), "Field 缺现有 Mask"
    for child in ("Text", "Placeholder"):
        g = _go_at(pf, "BG/CompactEditPanel/Field/EditInput/" + child)
        t = _mod().find_text_comp(pf, g)
        assert "m_VerticalOverflow: 1" in pf.doc[t], "%s 纵向溢出必须可见" % child


def test_mention_and_attach_preview_templates():
    pf = _pf()
    mp = _go_at(pf, "BG/Input/MentionPick")
    assert _has_comp(pf, mp, GUID_IMAGE), "浮层缺背景 Image"
    row = _go_at(pf, "BG/Input/MentionPick/Row")
    assert _has_comp(pf, row, GUID_BUTTON), "候选行模板缺 Button"
    btn = _comp_with(pf, row, GUID_BUTTON)
    assert pf.field(btn, "m_Transition") == "0", "候选行高亮由代码改 Image 颜色，Button 不做 ColorTint"
    ap = _go_at(pf, "BG/Input/AttachPreview")
    le = [c for c in re.findall(r"component: \{fileID: (\d+)\}", pf.doc[ap])
          if "306cc8c2b49d7114eaa3623786fc2126" in pf.doc[c]]
    assert le, "AttachPreview 缺 LayoutElement（ignoreLayout）"
    assert pf.field(le[0], "m_IgnoreLayout") == "1", "AttachPreview 必须 ignoreLayout 不扰动输入区布局"
    thumb = _go_at(pf, "BG/Input/AttachPreview/Thumb")
    assert _has_comp(pf, _go_at(pf, "BG/Input/AttachPreview/Thumb/Photo"), GUID_RAW), "Photo 不是 RawImage"
    assert _has_comp(pf, _go_at(pf, "BG/Input/AttachPreview/Thumb/Remove"), GUID_BUTTON), "Remove 缺 Button"
    assert _has_comp(pf, thumb, GUID_BUTTON) is False, "Thumb 根不该挂 Button"


def test_think_and_summary_templates():
    pf = _pf()
    think = _go_at(pf, "BG/Templates/ThinkGroup")
    assert _has_comp(pf, think, GUID_BUTTON), "ThinkGroup 根应可点（展开/收起）"
    assert pf.field(_go_at(pf, "BG/Templates/ThinkGroup/Header"), "m_IsActive") == "1"
    assert pf.field(_go_at(pf, "BG/Templates/ThinkGroup/Body"), "m_IsActive") == "0"
    sg = _go_at(pf, "BG/Templates/SummaryGroup")
    assert _has_comp(pf, sg, GUID_BUTTON) is False, \
        "SummaryGroup 根节点不许挂 Button（点修改会顺手把行收起来）"
    head = _go_at(pf, "BG/Templates/SummaryGroup/HeadRow")
    assert _has_comp(pf, head, "30649d3a9faa99c48a7b1166b86bf2a0"), "HeadRow 缺 HorizontalLayoutGroup"
    assert _has_comp(pf, _go_at(pf, "BG/Templates/SummaryGroup/HeadRow/Title"), GUID_BUTTON), \
        "Title 应是可点展开的按钮"
    assert _has_comp(pf, _go_at(pf, "BG/Templates/SummaryGroup/HeadRow/EditBtn"), GUID_BUTTON), \
        "EditBtn 缺 Button"


# ══════════════════════════════════════════════════════════════════
# B. 补丁脚本：幂等 + verify + 号段
# ══════════════════════════════════════════════════════════════════

def test_patch_script_is_idempotent_and_verifies():
    if not PREFAB.is_file():
        pytest.skip("AB 打包工程不在这台机器上")
    dev = str(ROOT / "scripts" / "dev")
    if dev not in sys.path:
        sys.path.insert(0, dev)
    import prefab_patch_chat_components as M
    text = _read(PREFAB)
    assert M.verify(text) is True
    assert M.patch(text, do_log=False) == text, "补丁不幂等 —— 重跑会改坏预制件"
    assert str(M.NEW_ID_BASE).startswith("889"), "新节点应占 889 号段"
    for bad in ("new GameObject", "AddComponent<"):
        pass


# ══════════════════════════════════════════════════════════════════
# C. C# 侧：CollectRefs + 绑定而不现搭
# ══════════════════════════════════════════════════════════════════

def test_collectrefs_finds_all_migrated_paths():
    ab = _read(UI / "AbChatPanel.cs")
    body_start = ab.index("private static ChatWindowRefs CollectRefs(Transform root)")
    body = ab[body_start:]
    found = set(re.findall(r'Find(?:Go|Rt|Comp<[^>]+>)\(\s*root\s*,\s*"([^"]+)"\s*\)', body))
    for p in NEW_PATHS:
        # 只要求 C# 引用的节点（文案/模板子节点不用全引，但这里都在列表里 —— 允许 Label 等子节点豁免）
        pass
    required = [
        "BG/ToolBtn", "BG/NoticeBtn", "BG/ToolSidePanel",
        "BG/ToolSidePanel/Head/Close", "BG/ToolSidePanel/Scroll",
        "BG/ToolSidePanel/Scroll/Viewport/Content",
        "BG/ToolSidePanel/Templates/Row", "BG/ToolSidePanel/Templates/Group",
        "BG/CompactEditPanel", "BG/CompactEditPanel/Field",
        "BG/CompactEditPanel/Field/EditInput", "BG/CompactEditPanel/Status",
        "BG/CompactEditPanel/Send", "BG/CompactEditPanel/Send/Label",
        "BG/CompactEditPanel/Head/Close",
        "BG/Scroll/NewMsgBtn", "BG/Scroll/NewMsgBtn/Label",
        "BG/Input/MentionPick", "BG/Input/MentionPick/Row",
        "BG/Input/AttachPreview", "BG/Input/AttachPreview/Thumb",
        "BG/Templates/ThinkGroup", "BG/Templates/SummaryGroup",
    ]
    for p in required:
        assert p in found, "CollectRefs 没有 Find(%r)" % p


def test_refs_has_fields_for_every_migrated_node():
    refs = _read(UI / "ChatWindowRefs.cs")
    for field in ("ToolButton", "NoticeButton", "ToolPanel", "ToolPanelClose", "ToolPanelScroll",
                  "ToolPanelContent", "ToolRowTemplate", "ToolGroupTemplate",
                  "CompactEditPanel", "CompactEditField", "CompactEditInput", "CompactEditStatus",
                  "CompactEditSend", "CompactEditSendLabel", "CompactEditClose",
                  "NewMsgButton", "NewMsgButtonLabel", "MentionPick", "MentionRowTemplate",
                  "AttachPreview", "AttachThumbTemplate", "ThinkGroupTemplate", "SummaryGroupTemplate"):
        assert re.search(r"public\s+[\w<>]+\s+%s\s*;" % field, refs), "ChatWindowRefs 缺字段 %s" % field


def test_panels_bind_instead_of_building_trees():
    """面板代码里不许再运行期现搭这些节点树（外观归预制件）。"""
    checks = {
        "ToolPanel.cs": ['new GameObject("ToolSidePanel")', 'MakeToolButton', 'AddComponent<Image>()',
                         'Bg.Find("ConfigBtn")'],
        "CompactEditPanel.cs": ['new GameObject("CompactEditPanel")', 'CloneInput', 'MakeInputFromScratch',
                                'NewButton('],
        "MentionPickPanel.cs": ['MakeRect("MentionPick"', 'AddComponent<VerticalLayoutGroup>()',
                                'AddComponent<ContentSizeFitter>()', 'AddComponent<Image>()'],
        "ImageAttachPreview.cs": ['new GameObject("ImageAttachPreview")', 'new GameObject("Thumb"',
                                  'new GameObject("Border")', 'new GameObject("Photo")',
                                  'new GameObject("Remove")'],
        "NoticeButton.cs": ['Instantiate(src.gameObject)'] ,
    }
    for name, needles in checks.items():
        src = _read(UI / name)
        if name == "NoticeButton.cs":
            seg = src.split("internal static GameObject EnsureChatButton", 1)[1].split(
                "internal static void SetChatButtonVisible", 1
            )[0]
            assert "Instantiate(" not in seg
            assert "bg.Find(ChatButtonName)" in seg
            continue
        for n in needles:
            assert n not in src, "%s 里还有运行期现搭节点：%s" % (name, n)


def test_chat_window_binds_migrated_components_in_init():
    win = _read(UI / "ChatWindow.cs")
    init = win[win.index("public void Init(ChatWindowRefs refs)"):]
    init = init[:init.index("{", init.index("EnsureOwnCanvas"))] if False else init[:init.index("Close();", init.index("public void Init(ChatWindowRefs refs)"))]
    for needle in ("ToolPanel.Bind(_r", "CompactEditPanel.Bind(_r", "ChatTemplates.Bind(_r)",
                   "ImageAttachPreview.Bind(_r)", "NoticeButton.EnsureChatButton(_r.Window)",
                   "_r.NewMsgButton"):
        assert needle in init, "ChatWindow.Init 缺绑定：%s" % needle
    assert "ToolPanel.Build(" not in win and "CompactEditPanel.Build(" not in win, "仍在运行期 Build"
    assert "ChatUiBuilder.MakeNewMsgButton" not in win, "仍在运行期新建新消息钮"
