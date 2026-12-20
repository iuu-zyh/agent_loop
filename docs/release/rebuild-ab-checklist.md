# 重打 AB 清单（10-31）

## 一、重打前：Unity 许可

根因不是"过期"，是**联不上配置源**：

    Unable to download configuration from remote source at:
      https://public-cdn.cloud.unity3d.com/config/production → timed out
    Licensing service disabled: Invalid configuration for licensing.
    Failed to acquire Licensing Service URL from configuration key: licensingServiceBaseUrl

而 CDN 现在返回的是一份 **unity.cn 国内版配置**（`license: https://license.unity.cn`），
里面没有国际版编辑器要的 `licensingServiceBaseUrl` 键。

做法：打开 Unity Hub → 登录 → 启动一次编辑器（能进就说明许可恢复了）。
Batchmode 与 Hub 走同一套许可，Hub 能进 batch 就能跑。

## 二、重打前：资产侧已就位（已核对）

| 项 | 状态 |
|---|---|
| `UIChatAi.prefab` 两个气泡 `m_LineSpacing` | 1.35 ✓ |
| 同上 `m_RichText` | 1 ✓ |
| 同上 `m_Alignment` | 0（左上）✓ |
| `npc气泡.png` spriteBorder | 38, 17, 35, 17 ✓ |
| `玩家气泡.png` spriteBorder | 10, 19, 40, 19 ✓ |
| ABBuildRunner 登记两张气泡图 | ✓（本轮补的，之前漏了） |
| 8 个登记路径磁盘存在 | ✓ |

## 三、重打

菜单：**游戏工具 → 更新 → 更新AB(自包含)**

或命令行（含中文路径，脚本须 UTF-8 带 BOM）：

    "C:\Program Files\Unity\Hub\Editor\2020.3.9f1\Editor\Unity.exe" -batchmode -quit \
      -projectPath "E:\SteamLibrary\steamapps\common\鬼谷八荒\Mod\modFQA\资源修改教程\ResBuildABProject" \
      -executeMethod ABBuildRunner.Run -logFile "F:\agent_loop\_ab_build.txt"

或用 Unity MCP（编辑器开着即可，不必 batchmode）：

    mcp__unity__execute_menu_item  menu_path="游戏工具/更新/更新AB(自包含)"
    mcp__unity__read_console       types=["log","error"]

判据（12-14 改）：日志必须同时出现

    [ABBuildRunner] 索引内 bundle 数 = 4 : ab/ui/uichatai.ab, ab/ui/uiconfigai.ab, ab/ui/uicontactai.ab, ab/ui/uinoticeai.ab
    [ABBuildRunner] ab/ui/uichatai.ab 依赖数=0 hash=...
    [ABBuildRunner] ab/ui/uiconfigai.ab 依赖数=0 hash=...
    [ABBuildRunner] ab/ui/uicontactai.ab 依赖数=0 hash=...
    [ABBuildRunner] ab/ui/uinoticeai.ab 依赖数=0 hash=...
    [ABBuildRunner] self-contained AB build done -> ...

任一行缺失 / 抛 `InvalidOperationException` = 构建有问题，**不要**当成成功。

## 四、重打后：核对（★ 不要看时间戳）

**12-14 教训**：看时间戳会误判。Unity 的 AB 构建是**内容寻址**的——
预制件没改动时算出的 hash 与旧产物一致，它**跳过重写**，mtime 保持旧日期，
这完全正常。反过来，曾经出现过"日志说 done、时间戳也变了、但实际是空包"的情况。
两种都说明时间戳不是判据。

**正确判据 = 比对 hash**：

    # 运行时日志里的 hash
    [ABBuildRunner] ab/ui/uichatai.ab 依赖数=0 hash=04fc132e...
    # 与之对应的分片 manifest
    grep -A2 "AssetFileHash" Assets/AssetBundle/ab/ui/uichatai.ab.manifest

两处 `Hash:` 一致 = 产物就是本次构建的产物。

另一条独立判据是根清单的 bundle 列表（必须恰好三项、Dependencies 为空）：

    cat Assets/AssetBundle/AssetBundle.manifest
    # 应看到 Info_0/1/2/3 = ab/ui/uichatai.ab / uiconfigai.ab / uicontactai.ab / uinoticeai.ab

**要强制重打**（想确认产物能重新生成时）：先 `touch` 一下预制件或改一处属性，
让内容 hash 真的变，再跑构建。

## 五、重打后：部署

    python3 scripts/dev/check_ab_fallback.py          # 先确认新包结构齐
    # 然后（只拷 ab/，assets/ 是依赖残留，别拷）：
    cp ResBuildABProject/Assets/AssetBundle/ab/ui/*.ab \
       <游戏>/ModExportData/Mod_Jgmg5L/ModRes/AssetBundle/ab/ui/

三处都要（E: 游戏目录、F: 编辑器工程、F: debug）。

## 六、验证生效

重启游戏，看 `Player.log`：

    [ChatWindow] 气泡文字版式兜底：...   ← 有这行 = 运行期兜底动过（新 AB 上应该消失或减少）
    [ChatUiBuilder] 共享字体 = 「...」 ...  ← 确认字体与行盒

新 AB 生效后，运行期兜底应该**不再需要改** padding/行距/border（预制件已经是目标值），
所以那行日志会消失 —— 这是"资产真的进去了"的反向证据。

## 七、已知坑（12-14 记录）

**坑 1：bundle 名必须全小写。**
`ABBuildRunner` 的三个 `*Bundle` 常量曾写成 `ab/UI/UIChatAi.ab`（含大写）。
Unity 会把 `assetBundleName` 统一转小写写进 `.meta`，所以：

- `.meta` 里看着是对的（小写）；
- `AssetDatabase.GetAllAssetBundleNames()` 返回的也是小写；
- 但代码里任何"按名字比对"（构建前校验、外部脚本）永远匹配不上。

现在 `Run()` 在构建前会打印索引内的 bundle 名并逐个断言，对不上直接抛
`InvalidOperationException`，不会再"默默打出空包还报成功"。

**坑 2：`Assign()` 之后要 `SaveAssets()`。**
`AssetImporter.assetBundleName` 的赋值是写 `.meta`，而 `AssetDatabase` 的内存索引
要一次保存/刷新才同步。清空旧名之后不保存，`BuildAssetBundles` 读到的仍是旧集合。
现在 `Run()` 在清空后和 `Assign` 后各调一次 `AssetDatabase.SaveAssets()`。

**坑 3：`BuildAssetBundles` 的返回值以前被忽略。**
返回 `null` 表示构建失败，旧代码照样打 "done"。现在会抛异常并逐个核对
`manifest.GetAssetBundleHash(...)` 非空。

**坑 4：不要把时间戳当判据** —— 见第四节。
