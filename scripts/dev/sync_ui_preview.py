#!/usr/bin/env python3
"""把 csharp/UI 的 UI 真源同步到 AB 工程的编辑器预览目录。

AB 工程（ResBuildABProject）的 `Assets/Editor/UiPreview/` 里放了一份 UI 真源副本，
这样 Unity 编辑器里的预览脚本（`游戏工具/预览/渲染须知两页` 等）能编译并运行
真正的 `NoticeCards.Fill`，产出「有内容」的渲染图。

副本是**手工复制**的，容易和 `csharp/UI/` 漂移。改过下面这些文件后跑一次本脚本：

    python3 scripts/dev/sync_ui_preview.py

然后到 Unity 里刷新（或等它自动编译），再执行预览菜单。
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "csharp" / "UI"
DST = Path("/mnt/e/SteamLibrary/steamapps/common/鬼谷八荒/Mod/modFQA/资源修改教程/"
           "ResBuildABProject/Assets/Editor/UiPreview")

# 预览需要的真源子集：NoticeCards 只依赖这些（不碰 g.ui / ModMain）
FILES = [
    "UiKit.cs",
    "ChatUiBuilder.cs",
    "BubbleTextCore.cs",
    "Theme.cs",
    "NoticeCore.cs",
    "NoticeContentCore.cs",
    "NoticeCards.cs",
]


def main() -> int:
    if not DST.is_dir():
        print(f"预览目录不存在：{DST}")
        return 1
    changed = 0
    for name in FILES:
        src = SRC / name
        dst = DST / name
        if not src.is_file():
            print(f"缺少真源：{src}")
            return 1
        if dst.is_file() and dst.read_bytes() == src.read_bytes():
            continue
        shutil.copyfile(src, dst)
        changed += 1
        print(f"同步 {name}")
    print(f"完成：{changed} 个文件有更新，其余 {len(FILES) - changed} 个已一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
