#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/build_exe_nuitka.py —— Nuitka 档：把 Python 侧**编译**成自包含 exe。

与 PyInstaller 档（`scripts/AgentLoopServer.spec` + `pack_release.build_exe()`）的关系
------------------------------------------------------------------------------------
**本脚本 = 发行路径（2026-09-19 起）。以后所有上线一律用 Nuitka。**
PyInstaller 档降级为**本地快速自测**（改提示词想看效果时用，16 秒 vs 5 分钟），
**不再对外发布** —— 它一条 `pyinstxtractor` 就能还原出 `.pyc`，保护是「防手滑」级别。

产物**同名、同位置、同启动契约** —— C# 侧一行都不用改：`ModPaths` 的判据是**可执行
文件名** `AgentLoopServer.exe`，它不关心这个文件是「打包的」还是「编译的」。
两者差别只在怎么造出来：

    PyInstaller : .py → .pyc → 塞进自解压归档   16 秒    pyinstxtractor 一条命令还原
    Nuitka      : .py → C  → 机器码            5~15 分  没有字节码可反

已知代价：Nuitka onefile 被杀软误报的概率更高（触发的是「释放到 %TEMP% 再执行」这条
dropper 行为判据，不是文件内容）。机制、证据与本机实测见 `docs/release/PACKAGING.md` §6.1/§6.2。
**这是用误报风险换源码保护的有意取舍。**

为什么单独一个脚本而不是塞进 pack_release.py：Nuitka 是**另一条工具链**（要 C 编译器、
构建时间长一个数量级、可能失败要退到 MinGW），和 16 秒的 PyInstaller 路径耦合在一起
只会让两条路互相拖累。发行流程是「本脚本出产物 → `pack_release.py --exe <产物>` 铺进工程」，
两步各自独立、都能单独重跑。

**本脚本必须由 Windows 侧的 venv python 执行**，不要用 WSL 的 python3 跑它
------------------------------------------------------------------------------------
① Nuitka 要调 C 编译器，整个编译过程都在 Windows 侧；
② WSL 的环境变量**不会**传给 Windows 进程 —— 实测 `PYTHONPATH` 与自定义变量到了
   Windows 侧都是 `None`（`WSLENV` 没登记的一律丢）。而「让 `import agent_loop`
   被解析到」靠的正是 `PYTHONPATH`。这件事只能在 Windows 进程**内部**做，
   本脚本就是那个进程 —— 所以它自己设 env 再拉子进程，不指望外面传进来。

用法（在 WSL 里）
------------------------------------------------------------------------------------
    cd /mnt/f/.agent_loop_build          # 别在 /home 下跑：cwd 会变成 UNC 路径，cmd.exe 不认
    /mnt/f/.agent_loop_build/pybuild/venv-nuitka/Scripts/python.exe \\
        'F:\\agent_loop\\scripts\\build_exe_nuitka.py'

首次准备（只需一次）：
    py -3.12 -m venv F:\\.agent_loop_build\\pybuild\\venv-nuitka
    <venv>\\Scripts\\python.exe -m pip install -U pip nuitka zstandard ordered-set
    <venv>\\Scripts\\python.exe -m pip install -r 'F:\\agent_loop\\requirements.txt'

本机工具链（已实测可用，2026-09-14）
------------------------------------------------------------------------------------
    Nuitka       4.2.1 / Python 3.12.2 (CPython Official) / Windows 11 x86_64
    C 编译器     cl 14.5 —— MSVC 14.50.35717，来自 "Visual Studio 生成工具 2026"
                 (C:\\Program Files (x86)\\Microsoft Visual Studio\\18\\BuildTools)
    Windows SDK  10.0.26100.0，装在 **C:\\Windows Kits\\10\\**（不是 Program Files 那个路径！）
    ccache       Nuitka 自带的 clcache，第二次构建起命中缓存会快很多

    冒烟测试（hello world，onefile）：67 秒，MSVC 编译 7 个 C 文件，产物 3.8 MB 可正常运行。

    ⚠ 注意 `%INCLUDE%` 里有一条 **F:\\vs2022\\VC\\Tools\\MSVC\\14.30.30705\\include** 的死路径
      （VS2022 曾装在 F 盘、已删除，环境变量没清）。它排在有效路径后面，目前无害，
      但若哪天 cl 报奇怪的找不到头文件，先怀疑它。
"""

from __future__ import annotations

import argparse
import os
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

# ---- 定位（本脚本在 Windows 侧跑，__file__ 天然是 Windows 路径）----------------
REPO = Path(__file__).resolve().parent.parent   # <仓库根> == Python 包 agent_loop 自身
PKG_PARENT = REPO.parent                        # 让 `import agent_loop` 能解析的那一层
SERVER_PY = REPO / "scripts" / "server.py"
PROMPTS = REPO / "prompts"
EXE_NAME = "AgentLoopServer.exe"

#: 可执行文件图标。**存在才带** —— 单测/CI 上不该因为没有图标就构建失败。
ICON_PATH = REPO / "docs" / "images" / "app.ico"

#: 版本号事实来源（与 `agent_loop/__init__.py` / `csharp/app/About.cs` 同源）。
#: 从包元数据里读，避免"三处手写易漂移"——打包时读不到就退到 0.0.0 并告警。
_VERSION_FALLBACK = "0.0.0"

#: 构建缓存在**仓库之外**。仓库根就是 Python 包本身，构建垃圾不能住在包里。
DEFAULT_OUT = PKG_PARENT / ".agent_loop_build" / "nuitka"
DEFAULT_STANDALONE_OUT = DEFAULT_OUT.with_name("nuitka-standalone")

#: 只带 prompts 且只作**兜底**（发行形态下 prompts 由 <Mod根>\prompts 提供，用户可编辑）。
#: **config.json 绝不内置** —— 那里面是用户的 API key，泄漏闸也会拦。
DATA_DIRS = [(PROMPTS, "agent_loop/prompts")]

#: 明确用不到的大件。Nuitka 只跟进真实 import，这份清单是**保险**而非主要瘦身手段：
#: 它防的是「某个 stdlib 模块顺手 import 了 tkinter」这类间接拖带。
EXCLUDES = [
    "tkinter", "pydoc_data", "test", "pytest", "_pytest",
    "numpy", "matplotlib", "scipy", "pandas", "PIL",
    "PyQt5", "PyQt6", "PySide2", "PySide6", "IPython", "notebook",
    "setuptools", "pip", "wheel",
    # 仓库根 == 包根，这些目录若被当成 agent_loop 的子包扫进来会白拉一堆依赖
    "agent_loop.tests", "agent_loop.backup", "agent_loop.reference",
    "agent_loop.scripts", "agent_loop.csharp", "agent_loop.dist", "agent_loop.docs",
]

#: 显式点名的包。`agent_loop` 是因为仓库布局非标准（根即包），不点名 Nuitka 未必当它是包；
#: `websockets` 顶层 `__init__` 不 import 具体实现（懒加载子模块），不点名会有
#: 「本机侥幸能跑、换台机器 ModuleNotFoundError」的隐性故障；
#: `openai` 在函数体内懒导入，缺了就静默退化成 Echo 复读（最难排查的一种"坏"）。
INCLUDE_PACKAGES = ["agent_loop", "websockets", "openai"]

# ---------------------------------------------------------------------------
# 可执行文件元数据（2026-12-14 加）—— 降低杀软误报的**第一层**
# ---------------------------------------------------------------------------
# 为什么加这个：VT 上 68 引擎报了 5 个，全部是 ML / 启发式
# （Symantec `ML.Attribute.HighConfident`、TACHYON `ML:Win64/Generic.T5`、
#  Trapmine `Malicious.high.ml.score`、McAfee 的通用族名 `Win/Malwarex.EFG`）——
# **没有一家命中真实木马特征码**。也就是说触发点不是"内容有毒"，是"形态可疑"。
#
# 当时产物的形态，逐条都是 ML 模型的输入特征：
#   · .rdata 18.7 MB、熵 7.998        → 一整块近随机数据，和加壳/dropper 同形
#   · 资源表**只有** MANIFEST          → 无 VERSIONINFO（公司/产品/版本/版权全空）
#   · 无 ICON                          → 匿名二进制
#   · 无数字签名
#   · 导入表只有 2 个 DLL              → 正常软件几十个
# 一个"匿名、没图标、没版本信息、没签名、只有一个巨大高熵块"的 PE，
# 在打分模型里就是加壳木马的经典画像。下面这些字段能把其中几条填掉。
#
# ⚠ 但**填不完**：高熵块是 onefile 压缩载荷的固有形态，签名要钱且有吊销风险。
#   本文件的定位是"把能填的填掉、把可疑度降下来"，不是"保证不报毒"。
#   真正的保底手段见 docs/release/PACKAGING.md 的「误报处置」。
#
# ⚠ CompanyName / ProductName **只能用 ASCII**（2026-12-14 实测崩溃）：
#   Nuitka 把这两个值写进 `build_definitions.h`（UTF-8 **无 BOM**），
#   而 cl 按系统代码页(936) 读它 —— 中文被拆成非法字节，`"` 提前截断，
#   报 `error C2001: 常量中有换行符`，整个构建失败。
#   试过 `CFLAGS=/utf-8`（会覆盖 Nuitka 自己的编译参数 → clcache 预处理失败）
#   和 `CL=/utf-8`（同样失败），都不行。
#   FileDescription / Copyright 走的是另一条路（Python ctypes 直接写 UTF-16），
#   **可以放中文** —— 实测已验证。
_META_COMPANY = "iuu-zyh"
_META_PRODUCT = "BahuangAgent"          # ASCII！中文会炸编译，见上
_META_DESC = "八荒智能体 · 对话服务"     # 中文 OK（UTF-16 路径）
_META_COPYRIGHT = "Copyright (C) 2026 iuu-zyh"


def _say(stream, tag: str, msg: str) -> None:
    """Windows 控制台默认 GBK —— `✓`/`✗` 这类字符会让 print 自己抛 UnicodeEncodeError。

    2026-09-14 踩到：构建**成功**、exe 已落盘，脚本却在最后一行成功日志上崩掉，
    退出码 1、控制台一片红 —— 看起来像构建失败，实际白等一场。
    `errors="replace"` 兜住任何非 GBK 字符（提示词里迟早会有人塞 emoji / 生僻字），
    别让「打印日志」这件事有机会杀掉一个已经成功的构建。
    """
    text = f"[nuitka] {tag}{msg}"
    try:
        print(text, file=stream, flush=True)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "utf-8"
        print(text.encode(enc, "replace").decode(enc, "replace"), file=stream, flush=True)


def log(msg: str) -> None:
    _say(sys.stdout, "", msg)


def die(msg: str) -> "None":
    _say(sys.stderr, "FAIL ", msg)
    raise SystemExit(1)


def preflight(args) -> None:
    """开跑前把「一定会失败」的情况挡掉 —— 编译一次十几分钟，不值得浪费在低级错误上。"""
    if os.name != "nt":
        die("本脚本必须由 **Windows 侧** 的 python 执行（Nuitka 要调 C 编译器）。\n"
            "       WSL 里请这样调：\n"
            "         cd /mnt/f/.agent_loop_build\n"
            "         /mnt/f/.agent_loop_build/pybuild/venv-nuitka/Scripts/python.exe "
            "'F:\\agent_loop\\scripts\\build_exe_nuitka.py'")
    if not SERVER_PY.is_file():
        die(f"入口脚本不存在：{SERVER_PY}")
    if not PROMPTS.is_dir():
        die(f"提示词目录不存在：{PROMPTS}")
    try:
        import nuitka  # noqa: F401
    except ImportError:
        die(f"当前解释器里没有 nuitka：{sys.executable}\n"
            f"      装它：{sys.executable} -m pip install -U nuitka zstandard ordered-set")
    if Path.cwd().drive == "":
        die("当前工作目录不是 Windows 盘符路径（UNC 路径下 cmd.exe 不工作）。\n"
            "      请先 cd 到 F: 之类的盘符目录再跑。")


def read_version() -> str:
    """读 `agent_loop/__init__.py` 的 `__version__`，用作 exe 的文件/产品版本号。

    为什么不用 `import agent_loop`：那会把整个包（含 websockets/openai）真导入一遍，
    而本函数只是要一个字符串常量。正则读源码更轻，也不会被"导入期的副作用"拖住。

    读不到不是错误：返回 fallback 并告警。版本号只影响 PE 元数据，
    不该让一次十几分钟的编译因为一个装饰性字段而失败。
    """
    init_py = REPO / "__init__.py"
    try:
        text = init_py.read_text(encoding="utf-8")
    except OSError as e:
        log(f"⚠ 读不到 {init_py}（{e}）→ 版本号退到 {_VERSION_FALLBACK}")
        return _VERSION_FALLBACK
    m = re.search(r'^__version__\s*=\s*["\']([0-9][0-9.]*)["\']', text, re.M)
    if not m:
        log(f"⚠ {init_py} 里没找到 __version__ → 退到 {_VERSION_FALLBACK}")
        return _VERSION_FALLBACK
    ver = m.group(1)
    # Nuitka 要求 1~4 段纯数字。'1.2.5-rc1' 这类会被它判非法并中止构建。
    if not re.fullmatch(r"\d+(\.\d+){0,3}", ver):
        log(f"⚠ 版本号 {ver!r} 不是 1~4 段纯数字 → 退到 {_VERSION_FALLBACK}"
            "（Nuitka 的 --file-version 只收数字）")
        return _VERSION_FALLBACK
    return ver


def build_command(args) -> list:
    standalone = getattr(args, "standalone", False)
    cmd = [sys.executable, "-m", "nuitka",
           "--standalone" if standalone else "--onefile",
           "--assume-yes-for-downloads",     # ccache / zstandard / 依赖扫描器，别卡在交互提问
           "--windows-console-mode=force",    # **不能**用 disable：会把 sys.stdout/stderr 设成 None
           f"--output-filename={EXE_NAME}",
           f"--output-dir={args.out}",
           f"--jobs={args.jobs}"]
    if args.no_report is False:
        cmd.append(f"--report={args.out / 'nuitka-report.xml'}")
    if getattr(args, "low_memory", False):
        cmd.append("--low-memory")
    if args.compiler != "auto":
        cmd.append({ "msvc": "--msvc=latest", "mingw64": "--mingw64" }[args.compiler])
    for pkg in INCLUDE_PACKAGES:
        cmd.append(f"--include-package={pkg}")
    for src, dest in DATA_DIRS:
        cmd.append(f"--include-data-dir={src}={dest}")
    for mod in EXCLUDES:
        cmd.append(f"--nofollow-import-to={mod}")

    # ---- 可执行文件元数据（降误报第一层，理由见文件顶部 _META_* 注释）----
    version = read_version()
    cmd += [
        f"--company-name={_META_COMPANY}",
        f"--product-name={_META_PRODUCT}",
        f"--file-version={version}",
        f"--product-version={version}",
        f"--file-description={_META_DESC}",
        f"--copyright={_META_COPYRIGHT}",
    ]
    if ICON_PATH.is_file():
        cmd.append(f"--windows-icon-from-ico={ICON_PATH}")
    else:
        log(f"⚠ 图标不存在，跳过（产物会是无图标二进制，杀软打分更差）：{ICON_PATH}")

    # ---- onefile 解包策略（降误报第二层）----
    # 默认 onefile 每次运行都解到 `%TEMP%/onefile_{PID}_{TIME}_{RANDOM}` 并事后删除 ——
    # 这**正是**微软在 Nuitka issue #3842 里给出的判据原话：
    #   "it drops Python files into the temporary directory along with an executable"
    # 行为沙箱里这和 dropper 完全同形。
    #
    # 改成固定缓存目录后，行为变成"首次解包到 <LocalAppData>/<Product>/<Version>，
    # 之后复用"，不再是"每次都往随机临时目录丢文件再执行"。
    #
    # ⚠ 安全性（实测过，不是推断）：缓存的复用判据是**逐文件 CRC32**
    #   （`OnefileBootstrap.c` 的 `getFileCRC32(target_path)` 比对 payload 里的校验值），
    #   不是"目录在就跳过"。所以改了代码但没升版本号，也不会跑到旧的解包内容 ——
    #   每个文件都会被校验、不一致就重写。
    # ⚠ 并发安全（也实测过）：4 个进程同时冷启动同一个缓存目录，全部成功。
    #
    # 用 {VERSION} 而非固定串：升版本自然换目录，旧目录留着由用户/清理工具处理，
    # 不冒险在多版本间复用。
    if not standalone:
        cmd.append("--onefile-tempdir-spec={CACHE_DIR}/{PRODUCT}/{VERSION}")
        cmd.append("--onefile-cache-mode=cached")

    if args.remove_output:
        cmd.append("--remove-output")
    cmd.append(str(SERVER_PY))
    return cmd


def _pe_resource_types(path: Path) -> "tuple | None":
    """读 PE 资源表里的**类型 ID 集合**（如 {3, 14, 16, 24}）。失败返回 None。

    为什么自己解析而不 `import pefile`：打包 venv 里只有 requirements 的依赖，
    没有 pefile；为了一个自检去动构建环境的依赖不值得。而资源类型表的解析
    只有几十行，且**格式十年没变**（IMAGE_RESOURCE_DIRECTORY 是 PE 最稳的部分）。

    正确性靠的不是"我读对了"，而是调用方的判据：
    产物里 CompanyName 等字符串确实在、类型集合里确实有 16(版本)/3(图标)。
    解析错了会立刻表现为"自检失败"，不会静默放行。
    """
    try:
        data = path.read_bytes()
        if data[:2] != b"MZ":
            return None
        e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
        if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
            return None
        n_sections = struct.unpack_from("<H", data, e_lfanew + 6)[0]
        size_opt = struct.unpack_from("<H", data, e_lfanew + 20)[0]
        opt = e_lfanew + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        # PE32=0x10b → 数据目录从 +96；PE32+=0x20b → 从 +112
        dd_off = opt + (112 if magic == 0x20B else 96)
        rsrc_rva, rsrc_size = struct.unpack_from("<II", data, dd_off + 2 * 8)
        if rsrc_rva == 0 or rsrc_size == 0:
            return set()

        # RVA → 文件偏移：靠节表
        sec_off = opt + size_opt
        sections = []
        for i in range(n_sections):
            b = sec_off + i * 40
            vsz, va, rawsz, rawptr = struct.unpack_from("<IIII", data, b + 8)
            sections.append((va, max(vsz, rawsz), rawptr))

        def rva2off(rva: int) -> "int | None":
            for va, span, rawptr in sections:
                if va <= rva < va + span:
                    return rawptr + (rva - va)
            return None

        base = rva2off(rsrc_rva)
        if base is None:
            return None
        n_named, n_id = struct.unpack_from("<HH", data, base + 12)
        types = set()
        for i in range(n_named + n_id):
            ent = base + 16 + i * 8
            name_or_id = struct.unpack_from("<I", data, ent)[0]
            if name_or_id & 0x80000000:
                continue          # 具名条目，资源类型都是数字 ID
            types.add(name_or_id)
        return types
    except Exception:
        return None


def verify_metadata(exe: Path) -> None:
    """构建后自检：版本信息与图标**真的进产物了吗**。不合格就 die()。

    为什么需要（与 AB 那次"日志说 done、实际打出空包"是同一类事故）：
      `--company-name` 这类参数是"传了就该生效"的装饰性选项。哪天 Nuitka 改了行为、
      或我们拼错参数名（Nuitka 对未知 `--xxx` 会直接报错，但对**已知但无效**的组合
      不会），产物**照样能跑**、日志照样说成功、`--selftest` 照样返回 0 ——
      只有 VT 上的分数会变差。而没有人会为了一个分数去复查构建命令。
      所以把它变成"构建失败"，而不是"下次有人记得看"。
    """
    types = _pe_resource_types(exe)
    if types is None:
        log("⚠ 自检跳过：PE 资源表解析失败（产物可能不是标准 PE，或格式又变了）")
        return

    problems = []
    # 16 = RT_VERSION(VERSIONINFO)，3 = RT_ICON + 14 = RT_GROUP_ICON
    if 16 not in types:
        problems.append("没有 VERSIONINFO 资源（公司/产品/版本/版权字段全部缺失）")
    if ICON_PATH.is_file() and 3 not in types:
        problems.append("没有 ICON 资源（传了 --windows-icon-from-ico 却没进产物）")

    # 字符串层面的独立复核：VERSIONINFO 里的字符串是 UTF-16LE，直接在字节里找。
    # 与上一条互为交叉验证 —— 资源表有 RT_VERSION 但内容是空的，同样没意义。
    try:
        raw = exe.read_bytes()
        for label, val in (("CompanyName", _META_COMPANY),
                           ("FileDescription", _META_DESC)):
            if val.encode("utf-16le") not in raw:
                problems.append(f"VERSIONINFO 里找不到 {label}={val!r}")
    except OSError as e:
        problems.append(f"复读产物失败：{e}")

    if problems:
        die("构建产物自检未通过 —— exe 能用，但杀软打分会更差（这正是要避免的）：\n"
            + "".join(f"      · {p}\n" for p in problems)
            + "      → 检查 build_command() 里的 --company-name/--product-name/"
              "--file-description/--copyright/--windows-icon-from-ico 是否还在，"
              "以及 Nuitka 是否改了这些选项的名字。")
    log(f"自检通过：资源类型 {sorted(types)}，VERSIONINFO 含中文描述，图标已嵌入")


def main() -> int:
    ap = argparse.ArgumentParser(description="用 Nuitka 编译出 AgentLoopServer.exe（Windows 侧运行）")
    ap.add_argument("--standalone", action="store_true", help="试验性的普通目录版；不覆盖默认 onefile 发行产物")
    ap.add_argument("--out", type=Path,
                    help=f"产物与中间目录（默认 {DEFAULT_OUT}，目录版默认 {DEFAULT_STANDALONE_OUT}）")
    ap.add_argument("--compiler", choices=["auto", "msvc", "mingw64"], default="auto",
                    help="C 编译器。auto = 让 Nuitka 自己挑（本机探测到 cl 14.5）")
    ap.add_argument("--jobs", type=int, default=8, help="并行编译数（默认 8）")
    ap.add_argument("--remove-output", action="store_true",
                    help="成功后删掉中间目录（首次调试别加，留着才能看生成的 C 代码）")
    ap.add_argument("--no-report", action="store_true", help="不生成 XML 报告")
    ap.add_argument("--low-memory", action="store_true",
                    help="省内存模式（压缩等级 22→3、不并行）。**内存吃紧的机器必开**："
                         "onefile 最后一步 zstd 压 18MB 载荷时，等级 22 会吃掉几 GB，"
                         "实测在本机（16GB，Windows 只剩 1.4GB 空闲）直接 "
                         "`ZstdError: Allocation error: not enough memory`，"
                         "而前面一千多个 C 文件的编译**全都白费**。"
                         "代价：产物略大（约 18MB → 22MB），压缩慢几十秒。")
    args = ap.parse_args()
    args.out = (args.out or (DEFAULT_STANDALONE_OUT if args.standalone else DEFAULT_OUT)).resolve()
    if args.standalone and args.out == DEFAULT_OUT.resolve():
        ap.error("目录版请使用独立的 --out，不要覆盖 onefile 的构建目录")
    if args.standalone and args.out.exists():
        ap.error("目录版需要尚不存在的 --out 目录，防止复用旧运行时文件")
    exe = (args.out / f"{SERVER_PY.stem}.dist" if args.standalone else args.out) / EXE_NAME

    preflight(args)
    args.out.mkdir(parents=True, exist_ok=not args.standalone)

    cmd = build_command(args)
    env = dict(os.environ)
    # ↓ 这两件事没法从外面传进来（WSL 环境变量到不了 Windows 进程），只能在这里做
    env["PYTHONPATH"] = str(PKG_PARENT)
    env.pop("PYTHONHOME", None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    log(f"仓库根      = {REPO}")
    log(f"PYTHONPATH  = {PKG_PARENT}   ← 让 `import agent_loop` 解析到本仓库")
    log(f"解释器      = {sys.executable}")
    log(f"编译器      = {args.compiler}")
    log(f"产物        = {exe}")

    # 探针：0.2 秒确认 `import agent_loop` 在**子进程**里解析得到。
    # 这一步很值——没有它，「env 没传给子进程」会以 Nuitka 内部
    # `FATAL: failed to locate package 'agent_loop'` 的形式炸出来，
    # 那句话指向的是 Nuitka 的包查找，跟真因（PYTHONPATH 没生效）差着两层（已踩过）。
    #
    # ★ 必须带 `-P`（PYTHONSAFEPATH，3.11+）★：`python -c` 默认把 cwd 放在 sys.path[0]，
    #   而仓库根里正躺着一个 `agent_loop.py`（顶层模块，不是包）—— 从仓库根启动构建时它
    #   抢在 PYTHONPATH 那份 `agent_loop`（= 仓库根目录本身）之前被解析，报的是
    #   `attempted relative import with no known parent package`，看着像包写坏了，
    #   实际是**同名遮蔽**。09-21 就为这个白跑一次构建（产物停在旧的那份，没人发现）。
    probe = subprocess.run(
        [sys.executable, "-P", "-c", "import agent_loop; print(agent_loop.__file__)"],
        env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        die(f"子进程里 `import agent_loop` 失败 —— PYTHONPATH 没生效。\n"
            f"      PYTHONPATH = {env.get('PYTHONPATH')!r}\n"
            f"      {probe.stderr.strip()}")
    got = probe.stdout.strip()
    want = str(PKG_PARENT / "agent_loop" / "__init__.py")
    if got.replace("/", "\\").lower() != want.lower():
        die(f"探针解析到了别处：{got}\n"
            f"      期望的是包本体 {want}\n"
            f"      → 十有八九是被同名的 `{REPO / 'agent_loop.py'}` 模块遮蔽了")
    log(f"探针        = agent_loop → {got}")

    log("命令：")
    log("  " + " ".join(f'"{c}"' if " " in c else c for c in cmd))

    t0 = time.time()
    r = subprocess.run(cmd, cwd=str(args.out), env=env)
    dt = time.time() - t0

    if r.returncode != 0:
        die(f"Nuitka 失败（退出码 {r.returncode}，耗时 {dt:.0f}s）\n"
            f"      换编译器试试：--compiler mingw64（会自动下载 winlibs，完全不依赖 MSVC/SDK）")
    if not exe.is_file():
        die(f"Nuitka 报成功但没看到产物：{exe}")

    # 构建后自检：元数据/图标**真的写进去了吗**。
    # 为什么值得单独验一次：这些参数是"传了就该生效"的装饰性选项，一旦哪天
    # Nuitka 改了行为（或参数拼错被静默忽略），产物**照样能跑**、日志照样说成功，
    # 只有 VT 上的分数会变差 —— 而没人会为了一个分数去复查构建命令。
    # 与 AB 打包那次"日志说 done、实际打出空包"是同一类事故，故同样处理：验，且失败就出声。
    verify_metadata(exe)

    log(f"完成：{exe}（{exe.stat().st_size / 1e6:.1f} MB，耗时 {dt:.0f}s = {dt / 60:.1f} 分）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
