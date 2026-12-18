# -*- coding: utf-8 -*-
"""UIChatAi.prefab —— 把对话窗里「运行期现搭」的组件迁进预制件（幂等 / 可重跑）。

## 为什么做这次迁移

对话窗原来有一批节点是 C# 在 `Init`/`Show` 里现搭的：
  · `ToolPanel`（右侧「可做的事」整棵树 + 顶栏「工具」钮）
  · `CompactEditPanel`（左侧「修改压缩纪要」整棵面板）
  · `NoticeButton`（顶栏「须知」钮，克隆 ConfigBtn）
  · `MentionPickPanel`（群聊 @ 候选浮层）
  · `ImageAttachPreview`（输入框上方图片缩略图条）
  · `ChatUiBuilder.MakeNewMsgButton`（「↓ N条新消息」浮动钮）
  · `ThinkGroup` / `SummaryGroup`（两种折叠行，原来 `new GameObject` 现搭）

结果是「UI 长什么样」散在 C# 里、预制件里看不到，改配色/尺寸要改代码重编译；
也和 `NoticePanel` 刚做完的「预制件是唯一外观真源、代码只管逻辑」不一致。
本脚本把上面这些节点/模板全部补进 `Assets/Resources/UI/UIChatAi.prefab`：

    BG （既有）
    ├─ NoticeBtn            顶栏「须知」钮（克隆 CompactBtn，x=-321.8，出厂隐藏）
    ├─ ToolBtn              顶栏「工具」钮（克隆 CompactBtn，x=-249.8，出厂隐藏）
    ├─ ToolSidePanel        右侧「可做的事」面板（300 宽，顶边 760，出厂隐藏）
    │   ├─ Head/Title + Close
    │   ├─ Scroll/Viewport/Content（ScrollRect + RectMask2D + VLG + CSF，带滚动条）
    │   └─ Templates/Row, Group（行/分组标题模板，隐藏）
    ├─ CompactEditPanel     左侧「修改压缩纪要」（600 宽，出厂隐藏）
    │   ├─ Head/Title + Close
    │   ├─ Field/EditInput（多行 InputField，克隆 ChatInput；Field 上有 RectMask2D）
    │   ├─ Status
    │   └─ Send/Label
    ├─ Scroll/NewMsgBtn     「↓ 新消息」浮动钮（滚动区底部居中，出厂隐藏）
    ├─ Input/MentionPick    @ 候选浮层（Image + VLG + CSF + Row 模板，出厂隐藏）
    ├─ Input/AttachPreview  图片缩略图条（LayoutElement ignoreLayout + Thumb 模板，出厂隐藏）
    └─ Templates/ThinkGroup, SummaryGroup（两种折叠行的模板，出厂隐藏）

所有新节点统一占 **889** 号段（`8890000000000000001` 起；先验空再分配）。

用法:
    python3 scripts/dev/prefab_patch_chat_components.py \
        --in  "<AB工程>/Assets/Resources/UI/UIChatAi.prefab" \
        --out "<同上>" --allow-protected-out
    --dry-run 只算不写；原地改先写 `.bak_chatcomps` 备份（仅在不存在时）。

幂等:
    以「BG 下是否已有 NoticeBtn」为分支开关；已有则走校验分支，一字不改。
"""
import argparse
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from prefab_patch_contact_groups import (          # noqa: E402
    Prefab, clone_bare, clone_subtree, find_text_comp, find_image_comp,
    yaml_str, ensure_backup, _fix_console,
)

# ---- 脚本 guid（Unity 2020.3 内置）----
GUID_IMAGE = "fe87c0e1cc204ed48ad3b37840f39efc"
GUID_TEXT = "5f7201a12d95ffc409449d95f23cf332"
GUID_BUTTON = "4e29b1a8efbd4b44bb3f3716e73f07ff"
GUID_VLG = "59f8146938fff824cb5fd77236b75775"
GUID_HLG = "30649d3a9faa99c48a7b1166b86bf2a0"
GUID_CSF = "3245ec927659c4140ac4f8d17403cc18"
GUID_LE = "306cc8c2b49d7114eaa3623786fc2126"
GUID_MASK = "31a19414c41e5ae4aae2af33fee712f6"  # stencil Mask
GUID_RECTMASK = "3312d7739989d2b4e91e6319e9a96d76"
GUID_RAW = "1344c3c82d62a2a41a3576d8abb8e3ea"

NEW_ID_BASE = 8890000000000000000
BACKUP_SUFFIX = ".bak_chatcomps"

# ---- 配色（与 C# 原色值逐字一致）----
HEAD_COLOR = "{r: 0.16, g: 0.17, b: 0.24, a: 1}"
TITLE_COLOR = "{r: 0.1, g: 0.11, b: 0.16, a: 1}"
SUB_COLOR = "{r: 0.44, g: 0.45, b: 0.52, a: 1}"
GROUP_COLOR = "{r: 0.34, g: 0.35, b: 0.42, a: 1}"
STATUS_COLOR = "{r: 0.42, g: 0.44, b: 0.5, a: 1}"
ROW_BG = "{r: 0.948, g: 0.94, b: 0.94, a: 1}"
ROW_BG_DIM = "{r: 0.9, g: 0.895, b: 0.895, a: 1}"
TOOL_PANEL_BG = "{r: 0.795, g: 0.78, b: 0.78, a: 1}"
EDIT_PANEL_BG = "{r: 0.862, g: 0.851, b: 0.851, a: 1}"
EDIT_BTN_BG = "{r: 0.2, g: 0.42, b: 0.75, a: 0.95}"
NEWMSG_BG = "{r: 0.24, g: 0.27, b: 0.38, a: 1}"
NEWMSG_TEXT = "{r: 0.94, g: 0.95, b: 0.98, a: 1}"
MENTION_BG = "{r: 0.964, g: 0.96, b: 0.956, a: 0.99}"
MENTION_ROW_IDLE = "{r: 0, g: 0, b: 0, a: 0}"
SCROLL_HIT = "{r: 0, g: 0, b: 0, a: 0.003921569}"   # 1/255，不能写 0（会被剔除，滚轮进不来）
SCROLL_VIEW_GREY = "{r: 0.52156866, g: 0.52156866, b: 0.52156866, a: 0}"

# ---- 版式（与 C# 原常量/原预制件逐项对齐）----
NOTICE_BTN_X = -321.8
TOOL_BTN_X = -249.8
TOP_BTN_Y = -20
TOP_BTN_W, TOP_BTN_H = 64, 40
TOOL_PANEL_W = 300
TOOL_HEAD_H = 52
TOOL_PAD_X = 10
TOOL_PAD_B = 12
TOOL_ROW_H = 54
TOOL_GROUP_H = 30
EDIT_PANEL_W = 600
EDIT_TOP_INSET = 40
EDIT_HEAD_H = 52
EDIT_PAD_X = 16
EDIT_PAD_B = 14
EDIT_BTN_W, EDIT_BTN_H = 120, 40
EDIT_STATUS_H = 22


def log(*a):
    print("[chat-comps]", *a)


def _num(v):
    return ("%g" % v)


def _xy(x, y):
    return "{x: %s, y: %s}" % (_num(x), _num(y))


def _stretch_off(anchor_min, anchor_max, pivot, off_min, off_max):
    """由 anchorMin/anchorMax/offsetMin/offsetMax/pivot 反算序列化要写的
    anchoredPosition / sizeDelta（Unity 公式，别手算）。"""
    sx = off_max[0] - off_min[0]
    sy = off_max[1] - off_min[1]
    px = off_min[0] + pivot[0] * sx
    py = off_min[1] + pivot[1] * sy
    return _xy(px, py), _xy(sx, sy)


def _vec2(v):
    return v if isinstance(v, str) else _xy(*v)


def set_rect(pf, rt, amin=None, amax=None, pos=None, size=None, pivot=None):
    if amin is not None:
        pf.set_field(rt, "m_AnchorMin", _vec2(amin))
    if amax is not None:
        pf.set_field(rt, "m_AnchorMax", _vec2(amax))
    if pos is not None:
        pf.set_field(rt, "m_AnchoredPosition", _vec2(pos))
    if size is not None:
        pf.set_field(rt, "m_SizeDelta", _vec2(size))
    if pivot is not None:
        pf.set_field(rt, "m_Pivot", _vec2(pivot))


def _set_font_field(pf, comp, key, value):
    """Text 的 m_FontData 字段是 4 空格缩进（`Prefab.set_field` 只认 2 空格）。"""
    pat = re.compile(r"(?m)^    %s: .*$" % re.escape(key))
    new, n = pat.subn(lambda m: "    %s: %s" % (key, value), pf.doc[comp])
    assert n == 1, "字体字段写入失败 %s.%s（命中 %d 次）" % (comp, key, n)
    pf.doc[comp] = new


def _set_nested_int(pf, comp, key, value):
    pat = re.compile(r"(?m)^    %s: -?\d+\s*$" % re.escape(key))
    new, n = pat.subn(lambda m: "    %s: %s" % (key, value), pf.doc[comp])
    assert n == 1, "嵌套字段写入失败 %s.%s（命中 %d 次）" % (comp, key, n)
    pf.doc[comp] = new


def set_padding(pf, comp, left, right, top, bottom):
    for k, v in (("m_Left", left), ("m_Right", right), ("m_Top", top), ("m_Bottom", bottom)):
        _set_nested_int(pf, comp, k, v)


def set_layout(pf, comp, spacing=None, align=None, ctrl_w=None, ctrl_h=None,
               expand_w=None, expand_h=None, scale_w=None, scale_h=None):
    pairs = (("m_Spacing", spacing), ("m_ChildAlignment", align),
             ("m_ChildControlWidth", ctrl_w), ("m_ChildControlHeight", ctrl_h),
             ("m_ChildForceExpandWidth", expand_w), ("m_ChildForceExpandHeight", expand_h),
             ("m_ChildScaleWidth", scale_w), ("m_ChildScaleHeight", scale_h))
    for k, v in pairs:
        if v is not None:
            pf.set_field(comp, k, str(v))


def comp_by_guid(pf, go_fid, guid):
    for c in re.findall(r"(?m)^  - component: \{fileID: (\d+)\}", pf.doc[go_fid]):
        if re.search(r"m_Script: \{fileID: \d+, guid: %s" % guid, pf.doc[c]):
            return c
    return None


def image_comp(pf, go_fid):
    c = comp_by_guid(pf, go_fid, GUID_IMAGE)
    assert c, "GO %s 上没有 Image" % pf.go_name(go_fid)
    return c


def text_comp(pf, go_fid):
    c = find_text_comp(pf, go_fid)
    assert c, "GO %s 上没有 Text" % pf.go_name(go_fid)
    return c


class Alloc(object):
    def __init__(self, base):
        self.n = base

    def take(self, count, pf):
        out = []
        for _ in range(count):
            self.n += 1
            fid = str(self.n)
            assert fid not in pf.doc, "新 fileID 撞号: " + fid
            out.append(fid)
        return out


def alloc_for(pf):
    span = [int(x) for x in pf.all_ids()
            if str(x).isdigit() and NEW_ID_BASE <= int(x) < NEW_ID_BASE + 1000]
    assert not span, ("889 号段已被占用（本补丁打过？或有人复用基址）：%s" % sorted(span))
    return Alloc(NEW_ID_BASE)


def add_comp(pf, alloc, go_fid, tpl_doc, overrides=None):
    """克隆一份组件文档挂到 go 上（只改 m_GameObject 与文件 id）。"""
    fid = alloc.take(1, pf)[0]
    head, body = tpl_doc.split("\n", 1)
    head = re.sub(r"&\d+$", "&" + fid, head)
    body = re.sub(r"(?m)^  m_GameObject: \{fileID: \d+\}",
                  "  m_GameObject: {fileID: %s}" % go_fid, body)
    pf.doc[fid] = head + "\n" + body
    pf.order.append(fid)
    m = re.search(r"(?m)^  m_Component:\n((?:  - component: \{fileID: \d+\}\n)+)", pf.doc[go_fid])
    assert m, "GO m_Component 结构变了: " + go_fid
    pf.doc[go_fid] = (pf.doc[go_fid][:m.end(1)]
                      + "  - component: {fileID: %s}\n" % fid
                      + pf.doc[go_fid][m.end(1):])
    if overrides:
        for k, v in overrides.items():
            pf.set_field(fid, k, v)
    return fid


def add_cr(pf, alloc, go_fid):
    """给 GO 补一个 CanvasRenderer（Graphic 渲染必需；从既有节点抄一份 222）。"""
    import re as _re
    for fid in pf.order:
        if pf.cls(fid) == "222":
            return add_comp(pf, alloc, go_fid, pf.doc[fid])
    raise AssertionError("预制件里找不到 CanvasRenderer 模板")


def adopt(pf, parent_rt, rt):
    """把 rt 挂到 parent_rt 的 m_Children 末尾，并设 m_Father / m_RootOrder。"""
    pf.set_father(rt, parent_rt)
    kids = pf.children(parent_rt)
    assert rt not in kids, "节点已挂过: " + rt
    pf.set_field(rt, "m_RootOrder", str(len(kids)))
    pf.set_children(parent_rt, kids + [rt])


def move_to_parent(pf, parent_rt, rt):
    old = pf.father_of(rt)
    if old not in ("0", None):
        old_kids = [k for k in pf.children(old) if k != rt]
        pf.set_children(old, old_kids)
    adopt(pf, parent_rt, rt)


def clone_go(pf, alloc, src_name, name=None):
    src = pf.find_go(src_name)
    assert src, "找不到克隆源 %s" % src_name
    go, rt, id_map = clone_subtree(pf, src, alloc)
    if name:
        pf.set_field(go, "m_Name", name)
    return go, rt, id_map


def clone_bare_go(pf, alloc, src_name, name):
    src = pf.find_go(src_name)
    assert src, "找不到克隆源 %s" % src_name
    go, rt = clone_bare(pf, src, alloc)
    pf.set_field(go, "m_Name", name)
    pf.set_children(rt, [])
    return go, rt


def make_empty(pf, alloc, name, parent_rt=None):
    go, rt = clone_bare_go(pf, alloc, "Title", name)
    pf.set_field(go, "m_IsActive", "1")
    set_rect(pf, rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 100), pivot=(0.5, 0.5))
    if parent_rt:
        adopt(pf, parent_rt, rt)
    return go, rt


def make_image(pf, alloc, name, parent_rt, color=None, sprite=None, type_=None,
               raycast=None, active=1):
    go, rt = clone_bare_go(pf, alloc, "BG", name)
    pf.set_field(go, "m_IsActive", str(active))
    img = image_comp(pf, go)
    if color is not None:
        pf.set_field(img, "m_Color", color)
    if sprite is not None:
        pf.set_field(img, "m_Sprite", sprite)
    if type_ is not None:
        pf.set_field(img, "m_Type", str(type_))
    if raycast is not None:
        pf.set_field(img, "m_RaycastTarget", "1" if raycast else "0")
    set_rect(pf, rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 100), pivot=(0.5, 0.5))
    if parent_rt:
        adopt(pf, parent_rt, rt)
    return go, rt


def style_text(pf, go, text=None, size=None, color=None, align=None, bold=None,
               rich=None, wrap=None, voverflow=None, line_spacing=None,
               raycast=None):
    tc = text_comp(pf, go)
    if text is not None:
        pf.set_field(tc, "m_Text", yaml_str(text))
    if color is not None:
        pf.set_field(tc, "m_Color", color)
    if raycast is not None:
        pf.set_field(tc, "m_RaycastTarget", "1" if raycast else "0")
    if size is not None:
        _set_font_field(pf, tc, "m_FontSize", str(int(size)))
    if align is not None:
        _set_font_field(pf, tc, "m_Alignment", str(int(align)))
    if bold is not None:
        _set_font_field(pf, tc, "m_FontStyle", "1" if bold else "0")
    if rich is not None:
        _set_font_field(pf, tc, "m_RichText", "1" if rich else "0")
    if wrap is not None:
        _set_font_field(pf, tc, "m_HorizontalOverflow", "0" if wrap else "1")
    if voverflow is not None:
        # 0 = Truncate, 1 = Overflow
        _set_font_field(pf, tc, "m_VerticalOverflow", "1" if voverflow == "overflow" else "0")
    if line_spacing is not None:
        _set_font_field(pf, tc, "m_LineSpacing", str(line_spacing))
    return tc


def make_text(pf, alloc, name, parent_rt, text="", size=14, color=TITLE_COLOR,
              align=0, bold=False, rich=False, wrap=True, voverflow="truncate",
              line_spacing=None, active=1):
    go, rt = clone_bare_go(pf, alloc, "BusyLabel", name)
    pf.set_field(go, "m_IsActive", str(active))
    style_text(pf, go, text=text, size=size, color=color, align=align, bold=bold,
               rich=rich, wrap=wrap, voverflow=voverflow, line_spacing=line_spacing,
               raycast=False)
    set_rect(pf, rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 24), pivot=(0.5, 0.5))
    if parent_rt:
        adopt(pf, parent_rt, rt)
    return go, rt


def clone_button(pf, alloc, name, parent_rt, label="", size=15, color=TITLE_COLOR,
                 align=4, bold=False, bg_color=None, sprite=None, active=1,
                 label_name="Label"):
    """克隆 CompactBtn（Image + Button + 子 Text），改名/改样式。"""
    go, rt, _ = clone_go(pf, alloc, "CompactBtn", name)
    pf.set_field(go, "m_IsActive", str(active))
    if bg_color is not None:
        img = image_comp(pf, go)
        pf.set_field(img, "m_Color", bg_color)
    if sprite is not None:
        pf.set_field(image_comp(pf, go), "m_Sprite", sprite)
    label_go = pf.child_go_named(go, "Text")
    assert label_go, "克隆按钮后找不到 Text 子节点"
    pf.set_field(label_go, "m_Name", label_name)
    style_text(pf, label_go, text=label, size=size, color=color, align=align,
               bold=bold, rich=False, wrap=True, voverflow="truncate", raycast=False)
    set_rect(pf, pf.rt_of_go(label_go), amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0), pivot=(0.5, 0.5))
    if parent_rt:
        adopt(pf, parent_rt, rt)
    return go, rt


def _templates(pf):
    """取得要复用/克隆的组件文档模板（来自同文件既有节点）。"""
    def doc(go_name, guid):
        go = pf.find_go(go_name)
        assert go, "模板源节点 %s 不存在" % go_name
        c = comp_by_guid(pf, go, guid)
        assert c, "%s 上没有 guid=%s 的组件" % (go_name, guid)
        return pf.doc[c]
    return {
        "vlg": doc("Content", GUID_VLG),
        "csf": doc("Content", GUID_CSF),
        "hlg": doc("NpcRow", GUID_HLG),
        "le": doc("NpcBubble", GUID_LE),
        "mask": doc("Viewport", GUID_MASK),
        "raw": doc("Npcavatar", GUID_RAW),
    }


def _button_box(pf, go, size=(64, 40)):
    """把按钮的 Button 颜色块设成与运行期 NewButton 一致的 ColorTint 档位。"""
    c = comp_by_guid(pf, go, GUID_BUTTON)
    assert c, "按钮上没有 Button"
    # 克隆源 CompactBtn 的 m_Transition/m_Colors 已与默认 Button 基本一致；
    # 对运行时新建的按钮（透明底/发送钮）显式写一遍更稳。
    pf.set_field(c, "m_Transition", "1")
    return c


def _set_button_colors(pf, go, highlighted="{r: 0.93, g: 0.93, b: 0.93, a: 1}",
                       pressed="{r: 0.85, g: 0.85, b: 0.85, a: 1}",
                       disabled="{r: 1, g: 1, b: 1, a: 0.5}", fade="0.08"):
    c = comp_by_guid(pf, go, GUID_BUTTON)
    assert c, "按钮上没有 Button"
    body = pf.doc[c]

    def sub(key, val):
        nonlocal body
        pat = re.compile(r"(?m)^    %s: .*$" % re.escape(key))
        body, n = pat.subn(lambda m: "    %s: %s" % (key, val), body)
        assert n == 1, "Button 颜色字段写入失败 %s（命中 %d）" % (key, n)

    sub("m_NormalColor", "{r: 1, g: 1, b: 1, a: 1}")
    sub("m_HighlightedColor", highlighted)
    sub("m_PressedColor", pressed)
    sub("m_ColorMultiplier", "1")
    sub("m_FadeDuration", fade)
    # disabled 颜色在 m_Colors 块里，和 InputField 的同名块不冲突（这是 Button 的 doc）
    sub("m_DisabledColor", disabled)
    pf.doc[c] = body


# ══════════════════════════════════════════════════════════════════
# 各子树构建
# ══════════════════════════════════════════════════════════════════

def _add_top_buttons(pf, alloc, bg_rt):
    for name, label, x in (("NoticeBtn", "须知", NOTICE_BTN_X),
                           ("ToolBtn", "工具", TOOL_BTN_X)):
        go, rt = clone_button(pf, alloc, name, None, label=label, size=18,
                              color="{r: 0.29, g: 0.275, b: 0.25, a: 1}", align=4,
                              active=0)
        set_rect(pf, rt, amin=(1, 1), amax=(1, 1),
                 pos=(x, TOP_BTN_Y), size=(TOP_BTN_W, TOP_BTN_H), pivot=(1, 0.5))
        adopt(pf, bg_rt, rt)


def _add_tool_panel(pf, alloc, bg_rt, tpl):
    root, rt = clone_bare_go(pf, alloc, "BG", "ToolSidePanel")
    pf.set_field(root, "m_IsActive", "0")
    set_rect(pf, rt, amin=(1, 0), amax=(1, 1), pos=(0, -40), size=(TOOL_PANEL_W, -40),
             pivot=(1, 1))
    img = image_comp(pf, root)
    pf.set_field(img, "m_Color", TOOL_PANEL_BG)
    pf.set_field(img, "m_Type", "1")
    pf.set_field(img, "m_RaycastTarget", "1")
    adopt(pf, bg_rt, rt)

    # ---- Head ----
    head, hrt = make_empty(pf, alloc, "Head", rt)
    pos, size = _stretch_off((0, 1), (1, 1), (0.5, 1),
                             (TOOL_PAD_X, -TOOL_HEAD_H), (-TOOL_PAD_X, 0))
    set_rect(pf, hrt, amin=(0, 1), amax=(1, 1), pos=pos, size=size, pivot=(0.5, 1))

    title, trt = make_text(pf, alloc, "Title", hrt, "可做的事", size=18,
                           color=HEAD_COLOR, align=3, bold=True, rich=False,
                           wrap=True)
    set_rect(pf, trt, amin=(0, 0), amax=(1, 1), pos=(-22, 0), size=(-44, 0), pivot=(0.5, 0.5))

    close, crt = clone_button(pf, alloc, "Close", hrt, "✕", size=15,
                              color=HEAD_COLOR, align=4,
                              bg_color="{r: 0, g: 0, b: 0, a: 0}",
                              sprite="{fileID: 0}", label_name="Label")
    set_rect(pf, crt, amin=(1, 0.5), amax=(1, 0.5), pos=(0, 0), size=(40, 40), pivot=(1, 0.5))

    # ---- Scroll（整棵克隆 BG/Scroll：ScrollRect/Viewport/Content/Scrollbar 内部引用自动重连）----
    scroll, srt, smap = clone_go(pf, alloc, "Scroll", "Scroll")
    adopt(pf, rt, srt)
    set_rect(pf, srt, amin=(0, 0), amax=(1, 1), pos=(0, -20), size=(-2 * TOOL_PAD_X, -(TOOL_HEAD_H + TOOL_PAD_B)),
             pivot=(0.5, 0.5))

    # 滚动区自带可命中的透明 Graphic（α 1/255，不能写 0）
    simg = image_comp(pf, scroll)
    pf.set_field(simg, "m_Color", SCROLL_HIT)
    pf.set_field(simg, "m_Sprite", "{fileID: 0}")
    pf.set_field(simg, "m_RaycastTarget", "1")

    srtcomp = comp_by_guid(pf, scroll, "1aa08ab6e0800fa44ae55d278d1423e3")
    assert srtcomp, "克隆的 Scroll 上没有 ScrollRect"
    pf.set_field(srtcomp, "m_Horizontal", "0")
    pf.set_field(srtcomp, "m_Vertical", "1")
    pf.set_field(srtcomp, "m_MovementType", "2")
    pf.set_field(srtcomp, "m_ScrollSensitivity", "30")
    pf.set_field(srtcomp, "m_VerticalScrollbarVisibility", "1")

    kids = pf.children(srt)
    # 克隆后子节点顺序：[Viewport, Scrollbar Vertical]
    vp_go = pf.child_go_named(scroll, "Viewport")
    sb_go = pf.child_go_named(scroll, "Scrollbar Vertical")
    assert vp_go and sb_go, "克隆的 Scroll 子节点不全：%s" % kids
    vp_rt = pf.rt_of_go(vp_go)
    # Viewport 修成满铺（右侧让出滚动条 16px）—— 原预制件 Viewport 是 0×0 退化矩形
    set_rect(pf, vp_rt, amin=(0, 0), amax=(1, 1), pos=(-8, 0), size=(-16, 0), pivot=(0.5, 0.5))

    sb_rt = pf.rt_of_go(sb_go)
    set_rect(pf, sb_rt, amin=(1, 0), amax=(1, 1), pos=(0, 0), size=(14, 0), pivot=(1, 1))

    content = pf.child_go_named(vp_go, "Content")
    assert content, "克隆的 Viewport 下没有 Content"
    crt = pf.rt_of_go(content)
    set_rect(pf, crt, amin=(0, 1), amax=(1, 1), pos=(0, 0), size=(0, 0), pivot=(0.5, 1))

    vlg_c = comp_by_guid(pf, content, GUID_VLG)
    csf_c = comp_by_guid(pf, content, GUID_CSF)
    assert vlg_c and csf_c, "克隆的 Content 上 VLG/CSF 不全"
    set_padding(pf, vlg_c, 0, 0, 2, 8)
    set_layout(pf, vlg_c, spacing=6, align=0, ctrl_w=1, ctrl_h=1,
               expand_w=1, expand_h=0, scale_w=0, scale_h=0)
    pf.set_field(csf_c, "m_HorizontalFit", "0")
    pf.set_field(csf_c, "m_VerticalFit", "2")

    # ---- Templates（行/分组头模板）----
    tpls, trt = make_empty(pf, alloc, "Templates", rt)
    pf.set_field(tpls, "m_IsActive", "0")
    set_rect(pf, trt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 100), pivot=(0.5, 0.5))

    row, rrt = clone_button(pf, alloc, "Row", None, "", size=17, color=TITLE_COLOR,
                            align=0, bold=False, bg_color=ROW_BG,
                            sprite="{fileID: 0}", active=0, label_name="Title")
    adopt(pf, trt, rrt)
    set_rect(pf, rrt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, TOOL_ROW_H), pivot=(0.5, 0.5))
    rimg = image_comp(pf, row)
    pf.set_field(rimg, "m_Type", "0")
    pf.set_field(rimg, "m_RaycastTarget", "1")
    _set_button_colors(pf, row)
    le = add_comp(pf, alloc, row, tpl["le"])
    pf.set_field(le, "m_PreferredHeight", str(TOOL_ROW_H))
    pf.set_field(le, "m_MinHeight", str(TOOL_ROW_H))
    title_go = pf.child_go_named(row, "Title")
    set_rect(pf, pf.rt_of_go(title_go), amin=(0, 1), amax=(1, 1), pos=(0, -19), size=(-24, 26),
             pivot=(0.5, 0.5))

    sub_go, sub_rt = make_text(pf, alloc, "Sub", rrt, "", size=11, color=SUB_COLOR,
                               align=0, bold=False, rich=False, wrap=True)
    set_rect(pf, sub_rt, amin=(0, 0), amax=(1, 0), pos=(0, 5), size=(-24, 17), pivot=(0.5, 0))
    # 子节点顺序：Title, Sub, FillMark
    # （Title 已挂；Sub 刚挂）

    mark, mrt = make_image(pf, alloc, "FillMark", rrt, color=ROW_BG_DIM,
                           sprite="{fileID: 0}", type_=0, raycast=False, active=0)
    set_rect(pf, mrt, amin=(0, 0.5), amax=(0, 0.5), pos=(0, 0), size=(3, TOOL_ROW_H - 22),
             pivot=(0, 0.5))
    # 重排 Row 子节点顺序（Title, Sub, FillMark）：adopt 已按创建顺序挂好

    grp, grt = make_text(pf, alloc, "Group", trt, "", size=13, color=GROUP_COLOR,
                         align=6, bold=True, rich=False, wrap=True, active=0)
    set_rect(pf, grt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, TOOL_GROUP_H),
             pivot=(0.5, 0.5))
    gle = add_comp(pf, alloc, grp, tpl["le"])
    pf.set_field(gle, "m_PreferredHeight", str(TOOL_GROUP_H))
    pf.set_field(gle, "m_MinHeight", str(TOOL_GROUP_H))
    return root


def _add_compact_edit(pf, alloc, bg_rt, tpl):
    root, rt = clone_bare_go(pf, alloc, "BG", "CompactEditPanel")
    pf.set_field(root, "m_IsActive", "0")
    set_rect(pf, rt, amin=(0, 1), amax=(0, 1), pos=(0, -EDIT_TOP_INSET),
             size=(EDIT_PANEL_W, 800 - EDIT_TOP_INSET), pivot=(0, 1))
    img = image_comp(pf, root)
    pf.set_field(img, "m_Color", EDIT_PANEL_BG)
    pf.set_field(img, "m_Type", "1")
    pf.set_field(img, "m_RaycastTarget", "1")
    adopt(pf, bg_rt, rt)

    # ---- Head ----
    head, hrt = make_empty(pf, alloc, "Head", rt)
    pos, size = _stretch_off((0, 1), (1, 1), (0.5, 1),
                             (EDIT_PAD_X, -EDIT_HEAD_H), (-EDIT_PAD_X, 0))
    set_rect(pf, hrt, amin=(0, 1), amax=(1, 1), pos=pos, size=size, pivot=(0.5, 1))
    title, trt = make_text(pf, alloc, "Title", hrt, "修改压缩纪要", size=18,
                           color=TITLE_COLOR, align=3, bold=True, rich=False, wrap=True)
    set_rect(pf, trt, amin=(0, 0), amax=(1, 1), pos=(-22, 0), size=(-44, 0), pivot=(0.5, 0.5))
    close, crt = clone_button(pf, alloc, "Close", hrt, "✕", size=15,
                              color=TITLE_COLOR, align=4,
                              bg_color="{r: 0, g: 0, b: 0, a: 0}",
                              sprite="{fileID: 0}", label_name="Label")
    set_rect(pf, crt, amin=(1, 0.5), amax=(1, 0.5), pos=(0, 0), size=(40, 40), pivot=(1, 0.5))

    # ---- Field + EditInput（克隆 ChatInput 整棵子树）----
    field, frt = make_empty(pf, alloc, "Field", rt)
    # 与旧运行期同形：四边拉伸，左/右 16、上 60（头+8）、下 92（状态行+按钮行）
    set_rect(pf, frt, amin=(0, 0), amax=(1, 1), pos=(0, 16), size=(-2 * EDIT_PAD_X, -152),
             pivot=(0.5, 0.5))
    add_comp(pf, alloc, field, tpl["mask"])

    ein, ert, _ = clone_go(pf, alloc, "ChatInput", "EditInput")
    adopt(pf, frt, ert)
    set_rect(pf, ert, amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(-4, -4), pivot=(0.5, 0.5))
    inp = comp_by_guid(pf, ein, "d199490a83bb2b844b9695cbf13b01ef")
    assert inp, "克隆的 EditInput 上没有 InputField"
    pf.set_field(inp, "m_LineType", "2")            # MultiLineNewline
    pf.set_field(inp, "m_CharacterLimit", "20000")
    pf.set_field(inp, "m_Text", "")
    # 正文/占位斜杠：左对齐、换行、纵向溢出可见（否则多行只看前四行）
    etext = pf.child_go_named(ein, "Text")
    eph = pf.child_go_named(ein, "Placeholder")
    assert etext and eph, "克隆的 EditInput 子节点不全"
    for child, txt, color in ((etext, "", "{r: 0.2901961, g: 0.27450982, b: 0.2509804, a: 1}"),
                              (eph, "在这里修改压缩纪要的正文……", "{r: 0, g: 0, b: 0, a: 0.5}")):
        go_c = pf.child_go_named(ein, "Text" if child == etext else "Placeholder")
        style_text(pf, go_c, text=txt, size=19, color=color, align=0, bold=False,
                   rich=False, wrap=True, voverflow="overflow", raycast=False)
        set_rect(pf, pf.rt_of_go(go_c), amin=(0, 0), amax=(1, 1), pos=(0, 0),
                 size=(-8, -8), pivot=(0.5, 0.5))

    # ---- Status ----
    status, srt = make_text(pf, alloc, "Status", rt, "", size=13, color=STATUS_COLOR,
                            align=3, bold=False, rich=False, wrap=True)
    pos, size = _stretch_off((0, 0), (1, 0), (0.5, 0),
                             (EDIT_PAD_X, EDIT_PAD_B + EDIT_BTN_H + 8),
                             (-EDIT_PAD_X, EDIT_PAD_B + EDIT_BTN_H + 8 + EDIT_STATUS_H))
    set_rect(pf, srt, amin=(0, 0), amax=(1, 0), pos=pos, size=size, pivot=(0.5, 0))

    # ---- Send ----
    send, snd_rt = clone_button(pf, alloc, "Send", rt, "发送", size=16,
                                color="{r: 1, g: 1, b: 1, a: 1}", align=4, bold=False,
                                bg_color=EDIT_BTN_BG, sprite="{fileID: 0}")
    set_rect(pf, snd_rt, amin=(1, 0), amax=(1, 0), pos=(-EDIT_PAD_X, EDIT_PAD_B),
             size=(EDIT_BTN_W, EDIT_BTN_H), pivot=(1, 0))
    simg = image_comp(pf, send)
    pf.set_field(simg, "m_Type", "0")
    pf.set_field(simg, "m_RaycastTarget", "1")
    _set_button_colors(pf, send)
    return root


def _add_newmsg_btn(pf, alloc, scroll_rt):
    go, rt = clone_button(pf, alloc, "NewMsgBtn", None, "↓ 新消息", size=13,
                          color=NEWMSG_TEXT, align=4, bold=False, bg_color=NEWMSG_BG,
                          sprite="{fileID: 10911, guid: 0000000000000000f000000000000000, type: 0}",
                          active=0)
    set_rect(pf, rt, amin=(0.5, 0), amax=(0.5, 0), pos=(0, 10), size=(150, 30), pivot=(0.5, 0))
    img = image_comp(pf, go)
    pf.set_field(img, "m_Type", "1")          # Sliced
    pf.set_field(img, "m_RaycastTarget", "1")
    _set_button_colors(pf, go)
    adopt(pf, scroll_rt, rt)
    return go


def _add_mention_pick(pf, alloc, input_rt, tpl):
    root, rt = clone_bare_go(pf, alloc, "BG", "MentionPick")
    pf.set_field(root, "m_IsActive", "0")
    set_rect(pf, rt, amin=(0, 0), amax=(1, 0), pos=(0, 4), size=(0, 34), pivot=(0, 0))
    img = image_comp(pf, root)
    pf.set_field(img, "m_Color", MENTION_BG)
    pf.set_field(img, "m_Sprite", "{fileID: 0}")
    pf.set_field(img, "m_Type", "0")
    pf.set_field(img, "m_RaycastTarget", "1")
    adopt(pf, input_rt, rt)

    vlg = add_comp(pf, alloc, root, tpl["vlg"])
    set_padding(pf, vlg, 6, 6, 6, 6)
    set_layout(pf, vlg, spacing=2, align=0, ctrl_w=1, ctrl_h=1,
               expand_w=1, expand_h=0, scale_w=0, scale_h=0)
    csf = add_comp(pf, alloc, root, tpl["csf"])
    pf.set_field(csf, "m_HorizontalFit", "0")
    pf.set_field(csf, "m_VerticalFit", "2")

    row, rrt = clone_button(pf, alloc, "Row", None, "", size=15, color=TITLE_COLOR,
                            align=3, bold=False, bg_color=MENTION_ROW_IDLE,
                            sprite="{fileID: 0}", active=0)
    adopt(pf, rt, rrt)
    set_rect(pf, rrt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 34), pivot=(0.5, 0.5))
    rimg = image_comp(pf, row)
    pf.set_field(rimg, "m_Type", "0")
    pf.set_field(rimg, "m_RaycastTarget", "1")
    btn = comp_by_guid(pf, row, GUID_BUTTON)
    pf.set_field(btn, "m_Transition", "0")     # 高亮交给代码改 Image 颜色（RowHot/RowIdle）
    le = add_comp(pf, alloc, row, tpl["le"])
    pf.set_field(le, "m_PreferredHeight", "34")
    pf.set_field(le, "m_MinHeight", "34")
    lbl = pf.child_go_named(row, "Label")
    assert lbl, "MentionPick Row 没有 Label"
    set_rect(pf, pf.rt_of_go(lbl), amin=(0, 0), amax=(1, 1), pos=(1, 0), size=(-18, 0),
             pivot=(0.5, 0.5))
    return root


def _add_attach_preview(pf, alloc, input_rt, tpl):
    root, rt = make_empty(pf, alloc, "AttachPreview", input_rt)
    pf.set_field(root, "m_IsActive", "0")
    set_rect(pf, rt, amin=(0, 0), amax=(1, 0), pos=(0, 154), size=(0, 72), pivot=(0.5, 0.5))
    le = add_comp(pf, alloc, root, tpl["le"])
    pf.set_field(le, "m_IgnoreLayout", "1")

    thumb, trt = make_empty(pf, alloc, "Thumb", rt)
    pf.set_field(thumb, "m_IsActive", "0")
    set_rect(pf, trt, amin=(0, 0.5), amax=(0, 0.5), pos=(0, 0), size=(72, 72), pivot=(0, 0.5))

    border, brt = make_image(pf, alloc, "Border", trt, color="{r: 0.12, g: 0.12, b: 0.14, a: 0.55}",
                             sprite="{fileID: 0}", type_=0, raycast=False)
    set_rect(pf, brt, amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(3, 3), pivot=(0.5, 0.5))

    photo, prt = make_empty(pf, alloc, "Photo", trt)
    set_rect(pf, prt, amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0), pivot=(0.5, 0.5))
    add_cr(pf, alloc, photo)
    add_comp(pf, alloc, photo, tpl["raw"], None)
    raw = comp_by_guid(pf, photo, GUID_RAW)
    pf.set_field(raw, "m_Color", "{r: 1, g: 1, b: 1, a: 1}")
    pf.set_field(raw, "m_RaycastTarget", "0")

    remove, rrt = clone_button(pf, alloc, "Remove", trt, "✕", size=12,
                               color="{r: 1, g: 1, b: 1, a: 0.92}", align=4, bold=False,
                               bg_color="{r: 0.1, g: 0.1, b: 0.12, a: 0.86}",
                               sprite="{fileID: 0}", label_name="Label")
    set_rect(pf, rrt, amin=(1, 1), amax=(1, 1), pos=(2, -2), size=(19, 19), pivot=(1, 1))
    rimg = image_comp(pf, remove)
    pf.set_field(rimg, "m_Type", "0")
    pf.set_field(rimg, "m_RaycastTarget", "1")
    lbl = pf.child_go_named(remove, "Label")
    set_rect(pf, pf.rt_of_go(lbl), amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0),
             pivot=(0.5, 0.5))
    return root


def _add_think_group(pf, alloc, templates_rt, tpl):
    root, rt = make_empty(pf, alloc, "ThinkGroup", templates_rt)
    pf.set_field(root, "m_IsActive", "0")
    set_rect(pf, rt, amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0), pivot=(0.5, 0.5))
    add_cr(pf, alloc, root)
    add_comp(pf, alloc, root, tpl["vlg"])
    # Image
    img = add_comp(pf, alloc, root, pf.doc[image_comp(pf, pf.find_go("BG"))])
    pf.set_field(img, "m_Color", "{r: 0, g: 0, b: 0, a: 0.1}")
    pf.set_field(img, "m_Sprite", "{fileID: 0}")
    pf.set_field(img, "m_Type", "0")
    pf.set_field(img, "m_RaycastTarget", "1")
    # Button
    btn_tpl_go = pf.find_go("CompactBtn")
    btn = add_comp(pf, alloc, root, pf.doc[comp_by_guid(pf, btn_tpl_go, GUID_BUTTON)])
    pf.set_field(btn, "m_TargetGraphic", "{fileID: %s}" % img)
    # VLG / CSF
    vlg_c = comp_by_guid(pf, root, GUID_VLG)
    set_padding(pf, vlg_c, 8, 8, 4, 4)
    set_layout(pf, vlg_c, spacing=2, align=0, ctrl_w=1, ctrl_h=1,
               expand_w=1, expand_h=0, scale_w=0, scale_h=0)
    csf_c = add_comp(pf, alloc, root, tpl["csf"])
    pf.set_field(csf_c, "m_HorizontalFit", "0")
    pf.set_field(csf_c, "m_VerticalFit", "2")

    header, hrt = make_text(pf, alloc, "Header", rt, "", size=14,
                            color="{r: 0, g: 0, b: 0, a: 1}", align=3, bold=True,
                            rich=True, wrap=False, voverflow="overflow")
    set_rect(pf, hrt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 20), pivot=(0.5, 0.5))

    body, brt = make_text(pf, alloc, "Body", rt, "", size=14,
                          color="{r: 0, g: 0, b: 0, a: 1}", align=0, bold=True,
                          rich=True, wrap=True, voverflow="overflow",
                          line_spacing="1.35", active=0)
    set_rect(pf, brt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 20), pivot=(0.5, 0.5))
    bcsf = add_comp(pf, alloc, body, tpl["csf"])
    pf.set_field(bcsf, "m_HorizontalFit", "0")
    pf.set_field(bcsf, "m_VerticalFit", "2")
    return root


def _add_summary_group(pf, alloc, templates_rt, tpl):
    root, rt = make_empty(pf, alloc, "SummaryGroup", templates_rt)
    pf.set_field(root, "m_IsActive", "0")
    set_rect(pf, rt, amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0), pivot=(0.5, 0.5))

    add_cr(pf, alloc, root)
    img = add_comp(pf, alloc, root, pf.doc[image_comp(pf, pf.find_go("BG"))])
    pf.set_field(img, "m_Color", "{r: 0.3, g: 0.4, b: 0.62, a: 0.12}")
    pf.set_field(img, "m_Sprite", "{fileID: 0}")
    pf.set_field(img, "m_Type", "0")
    pf.set_field(img, "m_RaycastTarget", "1")

    vlg_c = add_comp(pf, alloc, root, tpl["vlg"])
    set_padding(pf, vlg_c, 8, 8, 4, 4)
    set_layout(pf, vlg_c, spacing=2, align=0, ctrl_w=1, ctrl_h=1,
               expand_w=1, expand_h=0, scale_w=0, scale_h=0)
    csf_c = add_comp(pf, alloc, root, tpl["csf"])
    pf.set_field(csf_c, "m_HorizontalFit", "0")
    pf.set_field(csf_c, "m_VerticalFit", "2")

    # ---- HeadRow ----
    head, hrt = make_empty(pf, alloc, "HeadRow", rt)
    set_rect(pf, hrt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 24), pivot=(0.5, 0.5))
    add_cr(pf, alloc, head)
    hlg = add_comp(pf, alloc, head, tpl["hlg"])
    set_layout(pf, hlg, spacing=6, align=0, ctrl_w=1, ctrl_h=1,
               expand_w=0, expand_h=0, scale_w=0, scale_h=0)
    hle = add_comp(pf, alloc, head, tpl["le"])
    pf.set_field(hle, "m_PreferredHeight", "24")

    # ---- Title（可点展开）----
    title, trt = clone_button(pf, alloc, "Title", hrt, "", size=14,
                              color="{r: 0, g: 0, b: 0, a: 1}", align=3, bold=True,
                              bg_color="{r: 0, g: 0, b: 0, a: 0.002}",
                              sprite="{fileID: 0}", label_name="Label")
    set_rect(pf, trt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 24), pivot=(0.5, 0.5))
    timg = image_comp(pf, title)
    pf.set_field(timg, "m_Type", "0")
    pf.set_field(timg, "m_RaycastTarget", "1")
    tle = add_comp(pf, alloc, title, tpl["le"])
    pf.set_field(tle, "m_PreferredHeight", "24")
    pf.set_field(tle, "m_FlexibleWidth", "1")
    lbl = pf.child_go_named(title, "Label")
    style_text(pf, lbl, size=14, color="{r: 0, g: 0, b: 0, a: 1}", align=3, bold=True,
               rich=True, wrap=True, voverflow="overflow", raycast=False)
    set_rect(pf, pf.rt_of_go(lbl), amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0),
             pivot=(0.5, 0.5))

    # ---- EditBtn（「修改」钮，与标题是兄弟）----
    edit, ert = clone_button(pf, alloc, "EditBtn", hrt, "修改", size=12,
                             color="{r: 1, g: 1, b: 1, a: 1}", align=4, bold=True,
                             bg_color="{r: 0.2, g: 0.42, b: 0.75, a: 0.88}",
                             sprite="{fileID: 0}", label_name="Label")
    set_rect(pf, ert, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(56, 24), pivot=(0.5, 0.5))
    eimg = image_comp(pf, edit)
    pf.set_field(eimg, "m_Type", "0")
    pf.set_field(eimg, "m_RaycastTarget", "1")
    ele = add_comp(pf, alloc, edit, tpl["le"])
    pf.set_field(ele, "m_PreferredWidth", "56")
    pf.set_field(ele, "m_PreferredHeight", "24")
    elbl = pf.child_go_named(edit, "Label")
    style_text(pf, elbl, size=12, color="{r: 1, g: 1, b: 1, a: 1}", align=4, bold=True,
               rich=True, wrap=True, voverflow="overflow", raycast=False)
    set_rect(pf, pf.rt_of_go(elbl), amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0),
             pivot=(0.5, 0.5))

    # ---- Body ----
    body, brt = make_text(pf, alloc, "Body", rt, "", size=14,
                          color="{r: 0, g: 0, b: 0, a: 1}", align=0, bold=False,
                          rich=True, wrap=True, voverflow="overflow",
                          line_spacing="1.35", active=0)
    set_rect(pf, brt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(100, 20), pivot=(0.5, 0.5))
    bcsf = add_comp(pf, alloc, body, tpl["csf"])
    pf.set_field(bcsf, "m_HorizontalFit", "0")
    pf.set_field(bcsf, "m_VerticalFit", "2")
    return root


# ══════════════════════════════════════════════════════════════════
# 总装
# ══════════════════════════════════════════════════════════════════

def _stage(pf, do_log=True):
    bg = pf.find_go("BG")
    assert bg, "找不到根 BG"
    bg_rt = pf.rt_of_go(bg)
    alloc = alloc_for(pf)
    tpl = _templates(pf)

    _add_top_buttons(pf, alloc, bg_rt)
    _add_tool_panel(pf, alloc, bg_rt, tpl)
    _add_compact_edit(pf, alloc, bg_rt, tpl)

    scroll = pf.find_go("Scroll")
    assert scroll, "找不到 BG/Scroll"
    _add_newmsg_btn(pf, alloc, pf.rt_of_go(scroll))

    inp = pf.find_go("Input")
    assert inp, "找不到 BG/Input"
    inp_rt = pf.rt_of_go(inp)
    _add_mention_pick(pf, alloc, inp_rt, tpl)
    _add_attach_preview(pf, alloc, inp_rt, tpl)

    tpls = pf.find_go("Templates")
    assert tpls, "找不到 BG/Templates"
    tpls_rt = pf.rt_of_go(tpls)
    _add_think_group(pf, alloc, tpls_rt, tpl)
    _add_summary_group(pf, alloc, tpls_rt, tpl)

    if do_log:
        log("已追加 NoticeBtn / ToolBtn / ToolSidePanel / CompactEditPanel / NewMsgBtn / "
            "MentionPick / AttachPreview / ThinkGroup / SummaryGroup 模板")


def _ensure_tool_viewport_clip(pf):
    """Use rect clipping for tool rows, independent of the gameplay camera stencil.

    The cloned chat viewport used a stencil Mask with ShowMaskGraphic disabled.
    Preserve its transparent appearance and raycast contract after replacing that
    component in place; only the tool viewport is migrated.
    """
    viewport = _go_at(pf, "BG/ToolSidePanel/Scroll/Viewport")
    stencil = comp_by_guid(pf, viewport, GUID_MASK)
    rect_mask = comp_by_guid(pf, viewport, GUID_RECTMASK)
    if stencil:
        assert not rect_mask, "Tool viewport has two clipping components"
        pf.set_field(stencil, "m_Script", "{fileID: 11500000, guid: %s, type: 3}" % GUID_RECTMASK)
        old = "  m_ShowMaskGraphic: 0"
        assert pf.doc[stencil].count(old) == 1, "Unexpected tool stencil component"
        pf.doc[stencil] = pf.doc[stencil].replace(old,
            "  m_Padding: {x: 0, y: 0, z: 0, w: 0}\n  m_Softness: {x: 0, y: 0}")
    else:
        assert rect_mask, "Tool viewport has no authored clipping component"
    img = image_comp(pf, viewport)
    assert img, "Tool viewport lost its raycast Image"
    pf.set_field(img, "m_Color", "{r: 1, g: 1, b: 1, a: 0}")


def patch(text, do_log=True):
    pf = Prefab(text)
    assert pf.text() == text, "Prefab 拆分-拼回不一致（脚本自身的问题）"
    before = len(pf.order)
    if pf.find_go("ToolSidePanel") and pf.child_go_named(pf.find_go("Templates"), "ThinkGroup"):
        if do_log:
            log("对话窗组件已迁入预制件 → 跳过插入，校准工具视口裁剪后验证")
    else:
        _stage(pf, do_log)
    _ensure_tool_viewport_clip(pf)
    out = pf.text()
    if do_log and len(pf.order) != before:
        log("对象数 %d → %d（+%d）" % (before, len(pf.order), len(pf.order) - before))
    verify(out)
    return out


def _go_at(pf, path):
    parts = [s for s in path.strip("/").split("/") if s]
    go = pf.find_go(parts[0])
    assert go, "找不到节点 %s" % parts[0]
    for seg in parts[1:]:
        go = pf.child_go_named(go, seg)
        assert go, "路径 %s 在 %s 处断了" % (path, seg)
    return go


def verify(text):
    pf = Prefab(text)
    for path in ("BG/NoticeBtn", "BG/ToolBtn", "BG/ToolSidePanel",
                 "BG/ToolSidePanel/Head/Title", "BG/ToolSidePanel/Head/Close",
                 "BG/ToolSidePanel/Scroll/Viewport/Content",
                 "BG/ToolSidePanel/Templates/Row",
                 "BG/ToolSidePanel/Templates/Group",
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
                 "BG/Templates/SummaryGroup/Body"):
        _go_at(pf, path)

    # 关键几何
    notice_rt = pf.rt_of_go(_go_at(pf, "BG/NoticeBtn"))
    assert pf.field(notice_rt, "m_AnchoredPosition") == _xy(NOTICE_BTN_X, TOP_BTN_Y)
    tool_rt = pf.rt_of_go(_go_at(pf, "BG/ToolBtn"))
    assert pf.field(tool_rt, "m_AnchoredPosition") == _xy(TOOL_BTN_X, TOP_BTN_Y)
    panel_rt = pf.rt_of_go(_go_at(pf, "BG/ToolSidePanel"))
    assert pf.field(panel_rt, "m_SizeDelta") == _xy(TOOL_PANEL_W, -40)
    edit_rt = pf.rt_of_go(_go_at(pf, "BG/CompactEditPanel"))
    assert pf.field(edit_rt, "m_SizeDelta") == _xy(EDIT_PANEL_W, 800 - EDIT_TOP_INSET)
    field_rt = pf.rt_of_go(_go_at(pf, "BG/CompactEditPanel/Field"))
    assert pf.field(field_rt, "m_AnchorMin") == _xy(0, 0)
    assert pf.field(field_rt, "m_AnchorMax") == _xy(1, 1)
    # 输入框多行 + 字数上限
    edit_in = _go_at(pf, "BG/CompactEditPanel/Field/EditInput")
    inp = comp_by_guid(pf, edit_in, "d199490a83bb2b844b9695cbf13b01ef")
    assert pf.field(inp, "m_LineType") == "2", "EditInput 不是多行（MultiLineNewline）"
    assert pf.field(inp, "m_CharacterLimit") == "20000"
    # 滚动区有可命中的透明 Image + 视口遮罩
    tscroll = _go_at(pf, "BG/ToolSidePanel/Scroll")
    simg = image_comp(pf, tscroll)
    assert pf.field(simg, "m_RaycastTarget") == "1"
    assert pf.field(simg, "m_Color") == SCROLL_HIT
    vp = _go_at(pf, "BG/ToolSidePanel/Scroll/Viewport")
    assert comp_by_guid(pf, vp, GUID_RECTMASK), "ToolSidePanel Viewport 缺 RectMask2D"
    assert not comp_by_guid(pf, vp, GUID_MASK), "工具视口不应依赖 stencil Mask"
    assert pf.field(image_comp(pf, vp), "m_Color") == "{r: 1, g: 1, b: 1, a: 0}"

    # SummaryGroup 根节点不许挂 Button（点了「修改」不能顺手收起）
    sg = _go_at(pf, "BG/Templates/SummaryGroup")
    assert comp_by_guid(pf, sg, GUID_BUTTON) is None, "SummaryGroup 根节点挂了 Button"
    assert comp_by_guid(pf, _go_at(pf, "BG/Templates/SummaryGroup/HeadRow/Title"), GUID_BUTTON)
    assert comp_by_guid(pf, _go_at(pf, "BG/Templates/SummaryGroup/HeadRow/EditBtn"), GUID_BUTTON)

    # fileID 唯一
    ids = list(pf.order)
    assert len(ids) == len(set(ids)), "fileID 有重复"
    return True


def main(argv=None):
    _fix_console()
    ap = argparse.ArgumentParser(description="UIChatAi.prefab 迁入运行时组件（幂等）")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", dest="out", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--allow-protected-out", action="store_true")
    a = ap.parse_args(argv)

    outp = os.path.abspath(a.out)
    low = outp.replace("/", os.sep).lower()
    if not a.allow_protected_out:
        for p in ("/mnt/e/SteamLibrary/steamapps/common/鬼谷八荒/Mod/modFQA/资源修改教程/",
                  "e:\\steamlibrary\\steamapps\\common\\鬼谷八荒\\mod\\modfqa\\资源修改教程\\"):
            if p.replace("/", os.sep).lower() in low:
                log("拒绝写入受保护路径: %s" % outp)
                return 2
    src = open(a.inp, encoding="utf-8").read()
    out = patch(src)
    if out == src:
        log("无变化（已是目标态）")
        return 0
    if a.dry_run:
        log("dry-run：会产生改动（未写盘）")
        return 0
    if os.path.abspath(a.inp) == outp and not a.no_backup:
        ensure_backup(outp, outp + BACKUP_SUFFIX)
    with open(outp, "w", encoding="utf-8", newline="") as f:
        f.write(out)
    log("已写入 %s" % outp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
