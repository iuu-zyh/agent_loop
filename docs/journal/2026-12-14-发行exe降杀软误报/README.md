# 发行 exe 降杀软误报（2026-12-14）

## 起因

用户提供 VirusTotal 报告截图：`44bbd9c8cd1ddaecf3de74d19780ab2b1913d681e3d3df2054a158786c67d480`，
18.02 MB，`AgentLoopServer.exe`，**5/68 家标记恶意**。

用户的诉求是「我的 python 包不可能有毒，只是 exe 形式被误报，能不能针对图片信息优化」。

## 一、先判断这到底是"误报"还是"真有问题"

不能因为用户说不可能有毒就不查。实际做的是：

1. **看报毒的名字本身**。五家逐条：

   | 引擎 | 报的名字 | 性质 |
   |---|---|---|
   | Elastic | Malicious（高自信） | 启发式 |
   | Symantec | `ML.Attribute.HighConfident` | **ML 打分** |
   | Trapmine | `Malicious.high.ml.score` | **ML 打分** |
   | TACHYON | `ML:Win64/Generic.T5` | **ML 打分** |
   | McAfee | `Trojan:Win/Malwarex.EFG` | 通用族名 |

   关键：**没有一家命中真实木马家族的特征码**，全是 ML/启发式；`Malwarex` 本身就是
   厂商给"未知恶意程序"的占位名，不是某个具体病毒。

2. **扫二进制里有没有真恶意特征**。搜 `powershell`/`cmd.exe`/`VirtualAlloc`/
   `CreateRemoteThread`/`WriteProcessMemory`/`keylog`/`ransom`/`stealer`/`inject`/
   `WinExec`/`ShellExecute`/`schtasks`/`vssadmin`/`bcdedit` 等 —— 只有 1 个 `LoadLibrary`
   命中，那是正常的系统调用。**没有可疑 API。**

3. **确认源码里没有动态执行**。`importlib` 只有插件加载器一处（设计如此），
   `subprocess` 在运行期代码里**一处都没有**。

结论：用户说的对，是误报。但**误报的原因不在代码里**，而在产物的形态上 ——
这个区分决定了后面只能改「形态」，改代码是白费力气。

## 二、为什么 ML 会给它打高分：把形态逐条列出来

```
.rdata   18,786,304 B   entropy=7.998   一整块近随机数据，与加壳/dropper 同形
资源表   只有 [MANIFEST]                 无 VERSIONINFO（公司/产品/版本/版权全空）
                                        无 ICON
数字签名 无
导入表   仅 2 个 DLL (SHELL32, KERNEL32)  正常软件几十个
manifest assemblyIdentity name="Mini"    Nuitka 占位名未覆盖
```

一个"匿名、无图标、无版本信息、无签名、只有一个巨大高熵块、只导入 2 个 DLL"的 PE，
在打分模型里就是加壳木马的经典画像。

再叠加 §6.1 那条**行为**判据（微软在 Nuitka #3842 里的原话）：
onefile 引导器把「一个 exe + 一堆 Python 文件」释放到 `%TEMP%` 再执行 ——
行为沙箱里与 dropper 完全同形。

## 三、做了什么（每一件都实测过）

| 改动 | 针对的形态 | 验证 |
|---|---|---|
| 六件套 PE 元数据 | 资源表 `{24}` → `{16,24}` | `verify_metadata()` 构建后自检 |
| 图标 6 尺寸 | 加 `{3,14}`，不再匿名 | 同上 + 实读 VERSIONINFO |
| `--onefile-tempdir-spec` + `--onefile-cache-mode=cached` | 消除"每次往随机 %TEMP% 丢文件"的 dropper 行为 | 实跑 `--selftest` 看 `data_root` |

结果对比：

```
旧：资源类型 [(24, 'MANIFEST')]
新：资源类型 [(3,'ICON'), (14,'GROUP_ICON'), (16,'VERSIONINFO'), (24,'MANIFEST')]
      CompanyName / ProductName / FileDescription / LegalCopyright /
      ProductVersion / FileVersion / OriginalFilename / InternalName  ← 八字段齐全
```

解包路径：

```
旧：C:\Users\<用户>\AppData\Local\Temp\onefile_<PID>_<随机>\agent_loop
新：C:\Users\<用户>\AppData\Local\BahuangAgent\1.2.5\agent_loop
```

## 四、三个"本来会踩坑"的地方（都是实测出来的，不是推理）

### ① 中文元数据会直接炸掉构建

`--company-name="八荒智能体"` → `error C2001: 常量中有换行符` → 整个构建失败。

根因：Nuitka 把这两个值写进 `build_definitions.h`（UTF-8，**无 BOM**），
`cl` 按系统代码页 936 读它 → 中文被拆成非法字节、`"` 提前截断。

试过但**无效**的两条路：
- `CFLAGS=/utf-8` → 会覆盖 Nuitka 自己的编译参数 → `clcache: preprocessor failed`
- `CL=/utf-8` → 同样 `Error 2`

结论：`CompanyName`/`ProductName` **只能 ASCII**。
`FileDescription`/`Copyright` 走另一条路（Python `ctypes` 直接写 UTF-16），**中文没问题** ——
实测 `FileDescription = 八荒智能体 · 对话服务` 正确嵌入。

### ② 缓存复用的判据是逐文件 CRC32，不是"目录存在就跳过"

这是必须先确认的，否则会出现"改了代码却跑旧内容"这种最难查的故障
（本项目已有 `test_packaged_exe_is_not_stale` 这条护栏，正是因为踩过）。

读 `OnefileBootstrap.c`：`getFileCRC32(target_path)` 与 payload 里的校验值比对，
不一致就重写。**实测验证**：把缓存里 `prompts/sections/tool_usage.txt` 改成
`TAMPERED_BY_TEST`，重启 exe 后文件自动恢复成原文（md5 回到 `df9fe0db…`）。

这个顺带证明了一件重要的事：`bundled_prompts_root()` 的契约
（"每次启动都是全新的一份、用户改不到"）在缓存模式下**依然成立**。

### ③ 并发冷启动

C# Launcher 会先跑 `--selftest` 探测再正式启动，两者可能撞车。
实测 4 个进程同时冷启同一个缓存目录 —— 全部成功。

（早期观察到过前两次 `failed to open ... for writing`、第三次才成功，
但清空缓存后连跑 3 次都正常，判断是解压与磁盘刷新的时序竞争，未再复现。）

## 五、没做什么，以及为什么

| 方案 | 为什么不做 |
|---|---|
| 代码签名 | 正面作用最大，但要钱；且 #3842 那位作者是**签了名之后封得更狠**（签名被封） |
| `--onefile-no-compression` | 熵能降，但产物 18 MB → ~70 MB，创意工坊分发代价太大 |
| 回退 PyInstaller | `pyinstxtractor` 一条命令还原 `.pyc`，等于放弃源码保护换白名单 |
| `--standalone` | **唯一能真正绕开 dropper 判据**的路（微软原话），但要在 `ModAssets/` 摊 71 MB 目录 + 改 C# 路径解析。**备案未启用** |

## 六、验证

- 新产物 `c74db1cc1e61eaec62093ebd0441658720a34e0c17d065fc5e5173eb0054dc15`，19,440,640 B
- `--selftest` exit 0；`data_root` 已指向 `AppData\Local\BahuangAgent\1.2.5\`
- 缓存目录 39 个文件，**无 `.py`/`.pyc`** —— 源码保护不受影响
- 泄漏闸三项判据（API key / 开发机路径 / 用户名）全清
- 环境变量契约实测：Windows 侧设 `AGENT_LOOP_DATA` 后，用户根与内置根正确分开
- 已部署两处（游戏目录 + 编辑器工程），md5 一致
- 新增 6 条契约测试；全量 pytest **2565 passed, 7 skipped, 1 failed**（那 1 个是既有的
  `test_dialog_shell_exists_for_every_window_id`，读游戏 Excel，与本次无关）

## 七、重新上传 VT 的结果（用户已验）

`c74db1cc…` 重新上传 VirusTotal：**4/40**（旧版 `44bbd9c8…` 是 5/68）。

| 引擎 | 报的名字 | 相比旧版 |
|---|---|---|
| Microsoft | `Trojan:Win32/Wacatac.C!ml` | **新出现**（通用 ML 误报名，非特征码） |
| SecureAge | `Malicious` | 新（泛化名） |
| Tamiza/TACHYON | `ML:Win64/Generic.T5` | 仍在（旧版同家报的也是 ML） |
| Trapmine | `Malicious.high.ml.score` | 仍在 |

**消除的**：Symantec `ML.Attribute.HighConfident`、McAfee `Win/Malwarex.EFG`、
Elastic `Malicious`、TACHYON 旧版那条 —— 共 4 家不再报。

> 分母 40 vs 68：本次 30 多家是 `Timeout`/`Confirmed timeout`（引擎排队），
> 两次样本集不完全一致，不能直接拿 4 和 5 相减当净效果。

**结论（已决定不再继续）**：
- 剩余 4 家全是 ML 判读（`Wacatac.C!ml`、`ML:Win64/Generic.T5`、
  `Malicious.high.ml.score`、SecureAge 泛化名），**无一命中真实特征码**。
- 继续压只能上 `--standalone`（目录形态），代价是 `ModAssets/` 多 71 MB 目录 +
  改 C# 路径解析；且 Trapmine/Tamiza 这类纯 ML 厂商没有公开误报申诉通道。
- **用户决定：到此为止，不再处理。** 本 journal 与 PACKAGING.md §6.6 记录完整取舍，
  将来若要再动，从这里接着往下看即可。

## 八、留下的

1. **尚未实机**（游戏没启动）。`--selftest` 通过不等于进游戏正常；
   缓存目录这条路在真实游戏启动流程下还需要跑一次。
2. 若将来某家报出**具体木马家族名**（不是 `.*ml` / `Generic.*` / `Malwarex.*`），
   那是另一回事 —— 可能是某个依赖的 `.pyd` 被打包器误认，要单独查。
   当前这 4 家的报毒名都属于「通用/ML」类，按误报处理即可。
