"""Author the production contact controls in the existing uGUI prefab.

This patches a *copy* of UIContactAi.prefab. The production Assets replacement and
Unity MCP reimport/validation are a separate, explicitly reviewed step.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


OBJECT = re.compile(r"(?m)^--- !u!(\d+) &(-?\d+)\s*\n")
REF = re.compile(r"\{fileID: (-?\d+)\}")
COMPONENT = re.compile(r"(?m)^  - component: \{fileID: (-?\d+)\}")
IMAGE = "fe87c0e1cc204ed48ad3b37840f39efc"
TEXT = "5f7201a12d95ffc409449d95f23cf332"
BUTTON = "4e29b1a8efbd4b44bb3f3716e73f07ff"
LAYOUT = "306cc8c2b49d7114eaa3623786fc2126"
VERTICAL = "59f8146938fff824cb5fd77236b75775"
FITTER = "3245ec927659c4140ac4f8d17403cc18"
INPUT = "d199490a83bb2b844b9695cbf13b01ef"
TRACK, INK, TEAL, SELECTED = 0xF2F5F6, 0x242830, 0x126456, 0xD8F2EC
NEUTRAL, SECONDARY, ACTION, DIVIDER = 0xFBFDFD, 0xE7EFEE, 0xE9F5F2, 0xDAE5E5
DANGER, DANGER_INK, SUB, WHITE = 0xFAEAEB, 0x96383D, 0x56626A, 0xFFFFFF
NAVIGATION = (("All", "全部"), ("Friend", "好友"), ("Partner", "道侣"),
              ("Family", "亲人"), ("Sworn", "结义"), ("Master", "师傅"),
              ("Disciple", "徒弟"), ("Enemy", "仇人"))


def v(x, y):
    return f"{{x: {x:g}, y: {y:g}}}"


def ref(i):
    return f"{{fileID: {i}}}"


def vec(fields):
    return "{" + ", ".join(f"{a}: {b:.8g}" for a, b in fields) + "}"


def rgba(rgb, alpha=1.0):
    return vec(zip("rgba", [((rgb >> i) & 255) / 255 for i in (16, 8, 0)] + [alpha]))


def quoted(s):
    # Unity YAML uses double-quoted Unicode escapes for uGUI content.
    return json.dumps(s, ensure_ascii=True)


def field(body, key):
    m = re.search(r"(?m)^  " + re.escape(key) + r": *(.*)$", body)
    return m[1] if m else None


def update(body, **changes):
    for key, val in changes.items():
        body, count = re.subn(r"(?m)^  " + re.escape(key) + r":.*$",
                             lambda _: f"  {key}: {val}", body)
        if count != 1:
            raise ValueError((key, count))
    return body


class Prefab:
    """Small Unity YAML editor that preserves the original records and GUIDs."""
    def __init__(self, source):
        s = OBJECT.split(source)
        self.header = s[0]
        self.records = {}
        for i in range(1, len(s), 3):
            k = int(s[i+1])
            if k in self.records:
                raise ValueError(f"duplicate ID: {k}")
            self.records[k] = (int(s[i]), s[i+2])
        self.next = 8819000000000000000
        self.root = self.unique("UIContactAi")
        self.base = self.unique("BG")
        self.item = self.unique("ContactItem")
        self.tabs = self.unique("Tabs")
        self.friend = self.find("BG/Tabs/TabFriendBtn")
        self.row_name = self.find("BG/ContactItem/Name")
        self.image = self.get(self.mono(self.friend, IMAGE))
        self.round = field(self.image, "m_Sprite")
        self.text = self.get(self.mono(self.row_name, TEXT))
        self.button = self.get(self.mono(self.friend, BUTTON))
        self.canvas_renderer = self.get(self.component(self.friend, 222))
        self.layout = self.get(self.mono(self.item, LAYOUT))
        content = self.find("BG/ContactScroll/Viewport/Content")
        self.vertical = self.get(self.mono(content, VERTICAL))
        self.fitter = self.get(self.mono(content, FITTER))
        self.rect_template = self.get(self.rt(self.friend))
        self.go_template = self.get(self.friend)
        self.circle = field(self.get(self.mono(self.find("BG/ContactItem/ChatBtn"), IMAGE)), "m_Sprite")

    def get(self, i):
        return self.records[i][1]

    def set(self, i, b):
        self.records[i] = (self.records[i][0], b)

    def patch(self, i, **props):
        self.set(i, update(self.get(i), **props))

    def put(self, kind, body):
        while self.next in self.records:
            self.next += 1
        i = self.next
        self.next += 1
        self.records[i] = (kind, body)
        return i

    def name(self, i):
        return field(self.get(i), "m_Name").strip('"')

    def unique(self, name):
        matches = [i for i, (t, _) in self.records.items() if t == 1 and self.name(i) == name]
        if len(matches) != 1:
            raise ValueError((name, matches))
        return matches[0]

    def components(self, go):
        return [int(x) for x in COMPONENT.findall(self.get(go))]

    def component(self, go, typ):
        return next(i for i in self.components(go) if self.records[i][0] == typ)

    def mono(self, go, guid):
        return next(i for i in self.components(go) if self.records[i][0] == 114 and guid in self.get(i))

    def rt(self, go):
        return self.component(go, 224)

    def go_for(self, rt):
        return int(REF.fullmatch(field(self.get(rt), "m_GameObject"))[1])

    def kids(self, go):
        m = re.search(r"(?ms)^  m_Children:\n(.*?)(?=^  m_Father:)", self.get(self.rt(go)))
        return [self.go_for(int(x)) for x in REF.findall(m[1])] if m else []

    def find(self, path):
        cur = self.root
        for n in path.split("/"):
            cur = next((i for i in self.kids(cur) if self.name(i) == n), None)
            if cur is None:
                return None
        return cur

    def children(self, parent, children):
        r = self.rt(parent)
        b = self.get(r)
        seq = [self.rt(k) for k in children]
        text = "  m_Children:\n" + "".join(f"  - {ref(i)}\n" for i in seq) if seq else "  m_Children: []\n"
        b, count = re.subn(r"(?ms)^  m_Children:.*?\n(?=^  m_Father:)", lambda _: text, b)
        if count != 1:
            raise ValueError(("children", r))
        self.set(r, b)
        for j, i in enumerate(seq):
            if field(self.get(i), "m_RootOrder") != str(j):
                self.patch(i, m_RootOrder=j)

    def add(self, parent, child):
        self.children(parent, self.kids(parent) + [child])

    def attach(self, kind, go, data, **changes):
        cid = self.put(kind, update(data, m_GameObject=ref(go), **changes))
        b = self.get(go)
        slot = f"  - component: {ref(cid)}\n"
        b = re.sub(r"(?m)^  m_Layer:", lambda _: slot + "  m_Layer:", b, count=1)
        self.set(go, b)
        return cid

    def geometry(self, go, x=0, y=0, w=0, h=0, *, a=(0, 1), z=None, pivot=None):
        z = a if z is None else z
        pivot = a if pivot is None else pivot
        self.patch(self.rt(go), m_AnchorMin=v(*a), m_AnchorMax=v(*z), m_Pivot=v(*pivot),
                   m_AnchoredPosition=v(x, y), m_SizeDelta=v(w, h))

    def node(self, parent, name, x=0, y=0, w=0, h=0, *, active=True,
             a=(0, 1), z=None, pivot=None, fill=None, sprite="round", ray=False):
        go = self.put(1, "")
        rt = self.put(224, "")
        go_text = update(self.go_template, m_Name=name, m_IsActive=int(active), m_Layer=5)
        go_text = re.sub(r"(?ms)^  m_Component:.*?(?=^  m_Layer:)",
                         lambda _: f"  m_Component:\n  - component: {ref(rt)}\n", go_text)
        self.set(go, go_text)
        rt_text = re.sub(r"(?ms)^  m_Children:.*?\n(?=^  m_Father:)",
                         "  m_Children: []\n", self.rect_template)
        self.set(rt, update(rt_text, m_GameObject=ref(go), m_Father=ref(self.rt(parent)), m_RootOrder=0,
                            m_LocalPosition="{x: 0, y: 0, z: 0}",
                            m_LocalScale="{x: 1, y: 1, z: 1}"))
        self.geometry(go, x, y, w, h, a=a, z=z, pivot=pivot)
        self.add(parent, go)
        if fill is not None:
            self.attach(222, go, self.canvas_renderer)
            self.attach(114, go, self.image, m_Color=rgba(fill), m_RaycastTarget=int(ray),
                        m_Sprite={"round": self.round, "circle": self.circle, "flat": ref(0)}[sprite],
                        m_Type=0)
        return go

    def label(self, parent, name, txt, *, size=14, color=INK, align=4, x=0, y=0,
              w=0, h=0, a=(0, 0), z=(1, 1), pivot=(.5,.5), active=True):
        go = self.node(parent, name, x, y, w, h, active=active, a=a, z=z, pivot=pivot)
        self.attach(222, go, self.canvas_renderer)
        body = update(self.text, m_Color=rgba(color), m_Text=quoted(txt), m_RaycastTarget=0)
        for k, value in dict(m_FontSize=size, m_FontStyle=0, m_Alignment=align, m_RichText=0).items():
            body, count = re.subn(r"(?m)^    " + k + r":.*$", f"    {k}: {value}", body)
            if count != 1:
                raise ValueError(k)
        self.attach(114, go, body)
        return go

    def click(self, parent, name, txt, x=0, y=0, w=0, h=30, *,
              fill=NEUTRAL, ink=INK, selected=None, active=True, menu_row=False,
              a=(0, 1), z=None, pivot=None, sprite="round", label_name="Label",
              disclosure=False):
        go = self.node(parent, name, x, y, w, h, active=active, a=a, z=z, pivot=pivot,
                       fill=fill, sprite=sprite, ray=True)
        self.attach(114, go, self.button, m_TargetGraphic=ref(self.mono(go, IMAGE)))
        lx, lw, aln = (0, -28, 3) if menu_row else (-6, -20, 4) if disclosure else (0, -4, 4)
        self.label(go, label_name, txt, color=ink, align=aln, x=lx, w=lw, active=selected is not True)
        if selected is not None:
            sel = self.node(go, "Selected", active=selected, a=(0, 0), z=(1, 1), pivot=(.5, .5), fill=SELECTED)
            self.label(sel, "Label", txt, color=TEAL, align=aln, x=lx, w=lw)
        if disclosure:
            for j, (rz, dx) in enumerate(((-38, -14), (38, -10))):
                line = self.node(go, f"Chevron{j}", dx, -1, 5, 1.25, a=(1,.5), pivot=(.5,.5), fill=TEAL, sprite="flat")
                from math import sin, cos, radians
                theta = radians(rz)/2
                self.patch(self.rt(line), m_LocalRotation=vec([("x",0),("y",0),("z",sin(theta)),("w",cos(theta))]),
                           m_LocalEulerAnglesHint=f"{{x: 0, y: 0, z: {rz}}}")
        return go

    def layout_item(self, go, height=32, *, ignore=False):
        self.attach(114, go, self.layout, m_IgnoreLayout=int(ignore), m_MinHeight=-1,
                    m_PreferredHeight=height, m_FlexibleHeight=-1)

    def flow(self, go, *, padding=0, gap=4, fit=False):
        body = self.vertical
        for k in ("m_Left", "m_Right", "m_Top", "m_Bottom"):
            body = re.sub(r"(?m)^    " + k + r":.*$", f"    {k}: {padding}", body)
        self.attach(114, go, body, m_Spacing=gap, m_ChildAlignment=0,
                    m_ChildForceExpandWidth=1, m_ChildForceExpandHeight=0)
        if fit:
            self.attach(114, go, self.fitter, m_HorizontalFit=0, m_VerticalFit=2)

    def clone(self, source, parent, name):
        chain = []
        def collect(go):
            chain.extend((go, *self.components(go)))
            for c in self.kids(go):
                collect(c)
        collect(source)
        lookup = {i: self.put(self.records[i][0], "") for i in chain}
        for i in chain:
            b = REF.sub(lambda m: ref(lookup.get(int(m[1]), int(m[1]))), self.get(i))
            self.set(lookup[i], b)
        go = lookup[source]
        self.patch(go, m_Name=name)
        self.patch(self.rt(go), m_Father=ref(self.rt(parent)))
        self.add(parent, go)
        return go

    def serialize(self):
        return self.header + "".join(f"--- !u!{t} &{i}\n{b}" for i, (t,b) in self.records.items())


def author(source):
    p = Prefab(source)
    if p.find("BG/ContactRelations"):
        raise ValueError("Relations already present; use the saved pre-edit source for regeneration")
    bg = p.base
    # Keep the production Canvas and initial BG/Dim visibility. Only panel
    # geometry changes; the same existing game UI manager owns runtime lifecycle.
    p.patch(p.rt(bg), m_SizeDelta=v(500,800))
    stat = p.find("BG/Status")
    p.geometry(stat, 0, 20, -24, 18, a=(0,0), z=(1,0), pivot=(.5,0))
    # Keep the existing top-tab graphics and dimensions, add only missing slot.
    temp = p.clone(p.find("BG/Tabs/TabGroupBtn"), p.tabs, "TabTempBtn")
    p.patch(p.mono(p.kids(temp)[0], TEXT), m_Text=quoted("临时"))
    tabs = [p.find("BG/Tabs/"+n) for n in ("TabFriendBtn","TabRecentBtn","TabTempBtn","TabGroupBtn")]
    p.children(p.tabs, tabs)
    for j,t in enumerate(tabs):
        p.geometry(t, 0, 0, -4, -6, a=(j/4,0), z=((j+1)/4,1), pivot=(.5,.5))

    # The existing contact card remains the row template, including its asset-backed
    # portrait/art. Reserve the name span and author the two previously generated items.
    p.patch(p.rt(p.row_name), m_AnchoredPosition=v(-60,-16), m_SizeDelta=v(-264,32))
    dot = p.find("BG/ContactItem/UnreadDot")
    p.patch(p.rt(dot), m_AnchoredPosition=v(-103,0))
    remove=p.click(p.item,"RemoveBtn","✕",-51,0,32,32,fill=0xF26B6B,ink=WHITE,active=False,
            a=(1,.5),pivot=(1,.5),sprite="circle",label_name="Icon")
    p.label(remove,"ConfirmIcon","确认",size=11,color=WHITE,active=False)
    p.label(p.item,"RowTime","",size=11,color=SUB,align=5,x=-45,y=0,w=-116,h=-6,
            a=(1,.5),z=(1,1),pivot=(1,1),active=False)
    # Rect anchor width for the right-aligned time is a positive fixed span.
    p.geometry(p.find("BG/ContactItem/RowTime"), -90,-6,102,18,a=(1,1),pivot=(1,1))

    markers = p.node(bg,"ContactRelationLayout",active=False)
    p.node(markers,"ListDefault",0,-104,a=(.5,1))
    p.node(markers,"ListFilters",0,-196,a=(.5,1))
    p.node(markers,"ListActions",0,-234,a=(.5,1))
    p.node(markers,"StatusGroup",0,44,100,100,a=(.5,.5))
    p.node(markers,"MenuCompact",110,-194,a=(.5,1))
    p.node(markers,"MenuExpanded",110,-232,a=(.5,1))
    for k,limit in (("MenuCapacity",6),("ImportCapacity",10)):
        cap=p.node(markers,k)
        for j in range(limit):
            p.node(cap,f"Slot{j+1}")

    bar=p.node(bg,"ContactRelations",0,-100,484,126,a=(.5,1),pivot=(.5,1))
    p.node(bar,"Compact",0,0,484,88,fill=TRACK)
    p.node(bar,"Expanded",0,0,484,126,fill=TRACK,active=False)
    # Four across, two rows; prefab fixes this panel at the existing 500 logical px.
    for i,(key,label) in enumerate(NAVIGATION):
        p.click(bar,key,label,10+(i%4)*84,-10-(i//4)*38,78,30,selected=i==0)
    p.node(bar,"GroupDivider",349,-10,1,68,fill=DIVIDER,sprite="flat")
    p.click(bar,"Manage","自建分类",358,-10,116,30,fill=SECONDARY,ink=TEAL,selected=False,disclosure=True)
    p.click(bar,"Create","+ 新建",358,-48,116,30,ink=TEAL)
    actions=p.node(bar,"Actions",active=False)
    p.node(actions,"Divider",10,-82,464,1,fill=DIVIDER,sprite="flat")
    built=p.node(actions,"Builtin",active=False)
    p.click(built,"Import","导入游戏关系",10,-86,110,30,fill=ACTION,ink=TEAL)
    p.click(built,"Add","+ 加人",126,-86,64,30,fill=ACTION,ink=TEAL)
    custom=p.node(actions,"Custom",active=False)
    p.click(custom,"Add","+ 加人",10,-86,64,30,fill=ACTION,ink=TEAL)
    p.click(custom,"Delete","删除分类",80,-86,92,30,fill=DANGER,ink=DANGER_INK)
    box=p.node(bar,"Input",0,0,484,72,fill=TRACK,ray=True,active=False)
    entry=p.clone(p.find("BG/SearchOverlay/SearchInput"),box,"Field")
    p.geometry(entry,10,-19,354,34)
    p.patch(p.mono(entry,INPUT),m_CharacterLimit=12,m_Text=quoted(""))
    for child in p.kids(entry):
        p.patch(p.mono(child,TEXT),m_Text=quoted("新分类名（最多12字）" if p.name(child)=="Placeholder" else ""))
    p.click(box,"Confirm","确认",372,-21,47,30,fill=ACTION,ink=TEAL)
    p.click(box,"Cancel","取消",426,-21,47,30,fill=NEUTRAL,ink=SUB)

    menu=p.node(bg,"ContactRelationMenu",110,-194,264,64,a=(.5,1),pivot=(.5,1),
                fill=0xECEFF2,ray=True,active=False)
    p.flow(menu,padding=8,fit=True)
    listing=p.node(menu,"List")
    p.flow(listing)
    empty=p.label(listing,"Empty","暂无自建分类",color=SUB)
    p.layout_item(empty)
    model=p.click(menu,"RowTemplate","",h=32,selected=False,menu_row=True,active=False)
    p.layout_item(model)
    page=p.node(menu,"Page",active=False)
    p.layout_item(page)
    p.click(page,"Prev","上一页",0,0,60,32,ink=SUB)
    p.label(page,"Label","",color=SUB,x=0,w=-132)
    p.click(page,"Next","下一页",0,0,60,32,fill=ACTION,ink=TEAL,a=(1,1),pivot=(1,1))
    add=p.click(menu,"Create","+ 新建分类",h=32,fill=ACTION,ink=TEAL)
    p.layout_item(add)

    imp=p.node(bg,"ContactRelationImport",0,-242,484,190,a=(.5,1),pivot=(.5,1),
               fill=WHITE,ray=True,active=False)
    p.flow(imp,padding=10,fit=True)
    p.layout_item(p.label(imp,"Title","确认拉入",size=15),23)
    p.layout_item(p.label(imp,"Sub","曾移出的联系人须经你确认才能重新加入",size=12,color=SUB),22)
    ilist=p.node(imp,"List")
    p.flow(ilist)
    overflow=p.label(ilist,"Overflow","",size=12,color=SUB,active=False)
    p.layout_item(overflow,26)
    imod=p.click(imp,"RowTemplate","",h=36,fill=TRACK,active=False)
    p.layout_item(imod,36)
    # One input target per row, with an authored off/on graphic on the right.
    p.patch(p.mono(p.kids(imod)[0],TEXT),m_Enabled=0)
    p.label(imod,"Name","",size=14,x=-36,w=-104,align=3)
    p.node(imod,"CheckTrack",-12,0,60,26,a=(1,.5),pivot=(1,.5),fill=SECONDARY)
    checked=p.node(imod,"Check",-12,0,60,26,a=(1,.5),pivot=(1,.5),fill=SELECTED,active=False)
    p.label(checked,"Label","✓",color=TEAL)
    footer=p.node(imp,"Footer")
    p.layout_item(footer,42)
    for n,tx,x,w,fill,ink in (("All","全选",12,70,ACTION,TEAL),
            ("Confirm","确认拉入",174,138,TEAL,WHITE),("Cancel","取消",400,72,NEUTRAL,SUB)):
        btn=p.click(imp,n,tx,x,12,w,30,fill=fill,ink=ink,a=(0,0),pivot=(0,0))
        p.layout_item(btn,30,ignore=True)

    # All existing nodes, references and the original background stay intact.
    for path in ("BG/ContactRelations/All/Selected/Label",
                 "BG/ContactRelationMenu/RowTemplate",
                 "BG/ContactRelationImport/RowTemplate/Check",
                 "BG/ContactRelations/Input/Field", "BG/Tabs/TabTempBtn",
                 "BG/ContactItem/RemoveBtn/Icon", "BG/ContactItem/RowTime"):
        if p.find(path) is None:
            raise ValueError(path)
    return p.serialize()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    output=a.output.resolve()
    if "Assets" in output.parts or a.source.resolve()==output:
        parser.error("write a staged copy outside any Unity Assets directory")
    result=author(a.source.read_text(encoding="utf-8-sig"))
    with output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(result)
    print(output)


if __name__=="__main__":
    main()
