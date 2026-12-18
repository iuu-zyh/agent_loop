"""Refine production contact controls without regenerating their artwork or C# bindings."""
from __future__ import annotations
import argparse
from pathlib import Path
from prefab_patch_contact_relations import Prefab, IMAGE, TEXT, LAYOUT, rgba, ref


def refine(source: str) -> str:
    p=Prefab(source)
    bar="BG/ContactRelations"; menu="BG/ContactRelationMenu"
    imp="BG/ContactRelationImport"; layout="BG/ContactRelationLayout"
    names=("All","Friend","Partner","Family","Sworn","Master","Disciple","Enemy")
    def go(path):
        i=p.find(path)
        if i is None: raise ValueError(path)
        return i
    def rect(path,x,y,w,h,a=(0,1)):
        p.geometry(go(path),x,y,w,h,a=a)
    def show(path,b):
        p.patch(go(path),m_IsActive=int(b))
    def paint(path,rgb,alpha=1,ray=None):
        args=dict(m_Color=rgba(rgb,alpha),m_Sprite=ref(0),m_Type=0)
        if ray is not None: args["m_RaycastTarget"]=int(ray)
        p.patch(p.mono(go(path),IMAGE),**args)
    def ink(path,rgb):
        p.patch(p.mono(go(path),TEXT),m_Color=rgba(rgb))

    # Fit inside both the original 500-point paper and the 476-point card gutter.
    # Stretching the pill sprite into a tray produced false curved clipping edges.
    rect(bar,0,-101,452,111,(.5,1))
    for grouping in ("Compact","Expanded"):
        rect(bar+"/"+grouping,0,-75,452,1)
        paint(bar+"/"+grouping,0x9FBEB5,.60,False)
    for n in ("GroupDivider","Actions/Divider","Create"):
        show(bar+"/"+n,False)
    for i,name in enumerate(names):
        item=bar+"/"+name
        rect(item,i%4*115,-6-(i//4)*33,107,28)
        paint(item,0xFCFEFD,.05)
        paint(item+"/Selected",0xD9EEE8)
        ink(item+"/Label",0x33423F)
        ink(item+"/Selected/Label",0x125E53)
    item=bar+"/Manage"
    rect(item,348,-81,104,27)
    paint(item,0xEAF3EF)
    paint(item+"/Selected",0xD9EEE8)
    ink(item+"/Label",0x215D54)
    ink(item+"/Selected/Label",0x125E53)
    for key,x,w in (("Builtin/Import",0,111),("Builtin/Add",117,66),
                    ("Custom/Add",0,66),("Custom/Delete",74,90)):
        item=bar+"/Actions/"+key
        rect(item,x,-81,w,27)
        danger=key.endswith("Delete")
        paint(item,0xF6E9E8 if danger else 0xEAF3EF)
        ink(item+"/Label",0x843E43 if danger else 0x215D54)

    rect(bar+"/Input",0,0,452,111)
    paint(bar+"/Input",0xF4F9F6,1,True)
    rect(bar+"/Input/Field",10,-38,315,34)
    rect(bar+"/Input/Confirm",332,-40,48,30)
    rect(bar+"/Input/Cancel",389,-40,53,30)
    paint(bar+"/Input/Field",0xFFFFFF)
    paint(bar+"/Input/Confirm",0xD9EEE8)
    paint(bar+"/Input/Cancel",0xEDF2EF)

    for name in ("ListFilters","ListActions"): rect(layout+"/"+name,0,-225,0,0,(.5,1))
    for name in ("MenuCompact","MenuExpanded"): rect(layout+"/"+name,94,-214,0,0,(.5,1))
    rect(menu,94,-214,264,64,(.5,1))
    paint(menu,0xF8FCFA,1,True)
    paint(menu+"/RowTemplate",0xFFFFFF,.26)
    paint(menu+"/RowTemplate/Selected",0xDBEDE7)
    ink(menu+"/RowTemplate/Label",0x33423F)
    ink(menu+"/RowTemplate/Selected/Label",0x194D43)
    paint(menu+"/Page/Prev",0xEDF2EF)
    paint(menu+"/Page/Next",0xE2F1EB)
    paint(menu+"/Create",0xE1F1EB)
    ink(menu+"/Create/Label",0x1C6557)
    if p.find(menu+"/Hairline") is None:
        border=p.node(go(menu),"Hairline",a=(0,0),z=(1,1),pivot=(.5,.5))
        p.layout_item(border,0,ignore=True)
        for name,a,z,piv,w,h in (
            ("Top",(0,1),(1,1),(.5,1),0,1),("Bottom",(0,0),(1,0),(.5,0),0,1),
            ("Left",(0,0),(0,1),(0,.5),1,0),("Right",(1,0),(1,1),(1,.5),1,0)
        ):
            p.node(border,name,0,0,w,h,a=a,z=z,pivot=piv,fill=0xACCCC0,sprite="flat")

    rect(imp,0,-225,452,190,(.5,1))
    paint(imp,0xF8FCFA,1,True)
    rect(imp+"/All",12,12,70,30,(0,0))
    rect(imp+"/Confirm",157,12,138,30,(0,0))
    rect(imp+"/Cancel",368,12,72,30,(0,0))
    paint(imp+"/All",0xE2F1EB)
    paint(imp+"/Confirm",0x216B5B)
    paint(imp+"/Cancel",0xEDF2EF)
    rect(imp+"/RowTemplate",0,0,0,33)
    p.patch(p.mono(go(imp+"/RowTemplate"),LAYOUT),m_PreferredHeight=33)
    paint(imp+"/RowTemplate",0xEFF6F2)
    paint(imp+"/RowTemplate/CheckTrack",0xE3EFE8)
    paint(imp+"/RowTemplate/Check",0xCEE9DD)
    return p.serialize()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    a=cli.parse_args()
    if "Assets" in a.output.resolve().parts or a.output.resolve()==a.source.resolve():
        cli.error("write a verified staged copy outside the live Unity Assets directory")
    with a.output.open("x",encoding="utf-8",newline="\n") as f:
        f.write(refine(a.source.read_text(encoding="utf-8-sig")))


if __name__=="__main__":
    main()
