/// <summary>
/// ModIntelScanner —— 已装模组的**只读**枚举器（12-11 模组情报功能，主线程）。
///
/// 数据源（都不碰加密缓存文件、不做跨模组反射）：
///  ① `g.mod.modLoadData.mods`：游戏原生模组管理器（工坊/本地都经它），给
///     `modFolderName + isLoad` —— 这是"游戏认为装了哪些模组"的权威口径
///     （启动那个「载入了以下模组」弹窗同源）。
///  ② `<游戏根>/MelonLoader/Mods/*.dll`：插件型模组（MUSI 衣柜这类），给
///     文件名 + 文件版本资源（`FileVersionInfo`，纯文件元数据，不加载不反射）。
///  ③ 排除自己（Mod_Jgmg5L）。
///
/// 刻意不做的事：读其他模组的内部类型/字段（IL2CPP 反射跨版本脆、静默失效），
/// 解 `ModExportData.cache`（混淆格式）。拿不到描述就留空 —— 空描述比编造好，
/// AI 段里只列名字也是有效信息。
///
/// 进度：枚举分三段回调（面板据此走进度条），整轮 <1s；RPC 上行 `save_mod_intel`
/// 全局落盘（装了哪些模组是机器级事实，不随存档变）。
/// </summary>
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace AgentLoopBridge
{
    internal static class ModIntelScanner
    {
        /// <summary>扫描并上行。`onProgress(已完成段, 总段, 当前说明)`；
        /// `onDone(成功, 条数, 错误)`。仅主线程调用（触 g.mod）。</summary>
        public static void Scan(WsClient ws, Action<int, int, string> onProgress, Action<bool, int, string> onDone)
        {
            const int stages = 3;
            var items = new List<JObject>();
            try
            {
                onProgress?.Invoke(0, stages, "读取游戏模组管理器…");
                CollectNativeMods(items);
            }
            catch (Exception e)
            {
                ModMain.P("[ModIntel] 原生模组枚举失败（跳过该源）: " + e.Message);
            }
            try
            {
                onProgress?.Invoke(1, stages, "读取 MelonLoader 插件…");
                CollectMelonMods(items);
            }
            catch (Exception e)
            {
                ModMain.P("[ModIntel] 插件模组枚举失败（跳过该源）: " + e.Message);
            }
            onProgress?.Invoke(2, stages, "上报清单…");
            if (ws == null || !ws.IsConnected)
            {
                onDone?.Invoke(false, 0, "未连接智能体服务");
                return;
            }
            var p = new JObject { ["items"] = new JArray(items.ToArray()) };
            ws.SendRequest("save_mod_intel", p, resp =>
            {
                bool ok = resp?["ok"]?.Value<bool>() == true;
                int n = resp?["data"]?["count"]?.Value<int>() ?? 0;
                string err = ok ? "" : (resp?["error"]?.ToString() ?? "未知错误");
                ModMain.P("[ModIntel] 扫描上行：" + items.Count + " 条 → "
                          + (ok ? "已落盘 " + n + " 条" : "失败：" + err));
                onDone?.Invoke(ok, n, err);
            }, 10000);
        }

        private static void CollectNativeMods(List<JObject> into)
        {
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var j in into)
            {
                var n = (string)j["name"];
                if (!string.IsNullOrEmpty(n)) seen.Add(n);
            }
            dynamic mgr = g.mod;
            if (mgr == null) { ModMain.P("[ModIntel] g.mod 为空"); return; }

            // ★ 首选 `modDatas`（游戏「本地模组」管理界面同源：汉字名 + 描述都在
            //   ProjectData 里）。反编 dump 没有 ProjectData 的字段定义，用运行时
            //   探测：逐个试候选属性名，命中即缓存字段名（只探一次，后续复用）。
            int got = CollectFromModDatas(mgr, seen, into);
            ModMain.P("[ModIntel] modDatas 取到 " + got + " 个具名模组");
            if (got > 0) return;

            // 次选：loadModNames（实测部分版本给的是工坊数字 ID 而非显示名——
            // 全是数字时不如不要，留给工坊兜底带同样的 ID，至少可去重）。
            int byNames = CollectFromLoadNames(mgr, seen, into);
            ModMain.P("[ModIntel] loadModNames 取到 " + byNames + " 个");
            if (byNames > 0) return;

            CollectFromWorkshopDirs(seen, into);
        }

        private static string _nameField, _descField;   // 探测缓存（命中后不再试错）

        private static int CollectFromModDatas(dynamic mgr, HashSet<string> seen, List<JObject> into)
        {
            dynamic list = null;
            try { list = mgr.modDatas; } catch { }
            if (list == null) return 0;
            int cnt = 0;
            try { cnt = (int)list.Count; } catch { }
            string[] nameCands = _nameField != null ? new[] { _nameField }
                : new[] { "modName", "name", "title", "showName", "modShowName" };
            string[] descCands = _descField != null ? new[] { _descField }
                : new[] { "modDescription", "description", "desc", "introduce" };
            int got = 0;
            for (int i = 0; i < cnt; i++)
            {
                dynamic d = null;
                try { d = list[i]; } catch { continue; }
                if (d == null) continue;
                string name = null, desc = null;
                foreach (var f in nameCands)
                {
                    try { name = (string)d.GetType().GetProperty(f)?.GetValue(d, null); } catch { }
                    if (string.IsNullOrEmpty(name)) { try { name = ((object)d).GetType().GetField(f)?.GetValue(d)?.ToString(); } catch { } }
                    if (!string.IsNullOrEmpty(name)) { if (_nameField == null) _nameField = f; break; }
                }
                foreach (var f in descCands)
                {
                    try { desc = (string)d.GetType().GetProperty(f)?.GetValue(d, null); } catch { }
                    if (string.IsNullOrEmpty(desc)) { try { desc = ((object)d).GetType().GetField(f)?.GetValue(d)?.ToString(); } catch { } }
                    if (!string.IsNullOrEmpty(desc)) { if (_descField == null) _descField = f; break; }
                }
                if (string.IsNullOrEmpty(name)) continue;
                if (name.IndexOf("八荒智能体", StringComparison.Ordinal) >= 0) continue;
                if (!seen.Add(name)) continue;
                into.Add(MakeItem(name, "game", "", "", string.IsNullOrEmpty(desc) ? "游戏模组（已加载）" : desc));
                got++;
            }
            return got;
        }

        private static int CollectFromLoadNames(dynamic mgr, HashSet<string> seen, List<JObject> into)
        {
            int got = 0;
            try
            {
                dynamic names = mgr.loadModNames;
                int cnt = 0;
                try { cnt = (int)names.Count; } catch { }
                for (int i = 0; i < cnt; i++)
                {
                    string name = null;
                    try { name = ((object)names[i]).ToString(); } catch { }
                    if (string.IsNullOrEmpty(name)) continue;
                    if (name.IndexOf("八荒智能体", StringComparison.Ordinal) >= 0) continue;
                    if (!seen.Add(name)) continue;
                    into.Add(MakeItem(name, "game", "", "", "游戏模组（已加载）"));
                    got++;
                }
            }
            catch (Exception e)
            {
                ModMain.P("[ModIntel] loadModNames 读取失败: " + e.Message);
            }
            return got;
        }

        private static void CollectFromWorkshopDirs(HashSet<string> seen, List<JObject> into)
        {
            // 兜底：运行时入口全空时直接数目录——两处都扫（12-11 用户指出）：
            //   ① 工坊订阅：`<Steam>/steamapps/workshop/content/1468810/*`
            //   ② 本地导出：`<游戏根>/ModExportData/*`（编辑器导出、不走工坊的模组）
            // 名字只有文件夹 ID，聊胜于无；主路径仍是 modDatas 的汉字名。
            try
            {
                string dataDir = Application.dataPath;
                string gameRoot = Path.GetDirectoryName(Path.GetDirectoryName(dataDir.TrimEnd('/', '\\')));
                if (string.IsNullOrEmpty(gameRoot)) return;
                int before = into.Count;
                string content = Path.Combine(Path.Combine(gameRoot, "steamapps", "workshop", "content"), "1468810");
                if (!Directory.Exists(content))
                    content = Path.Combine(Path.GetDirectoryName(gameRoot) ?? "", "workshop\\content\\1468810");
                ScanModDirs(content, seen, into, "游戏模组（工坊目录）");
                ScanModDirs(Path.Combine(gameRoot, "ModExportData"), seen, into, "游戏模组（本地导出）");
                ModMain.P("[ModIntel] 目录兜底新增 " + (into.Count - before) + " 条，共 " + into.Count + " 条");
            }
            catch (Exception e2)
            {
                ModMain.P("[ModIntel] 目录兜底失败: " + e2.Message);
            }
        }

        private static void ScanModDirs(string root, HashSet<string> seen, List<JObject> into, string desc)
        {
            if (string.IsNullOrEmpty(root) || !Directory.Exists(root)) return;
            foreach (var dir in Directory.GetDirectories(root))
            {
                string id = Path.GetFileName(dir);
                if (string.IsNullOrEmpty(id)) continue;
                try
                {
                    if (File.Exists(Path.Combine(dir, "ModCode", "dll", "MOD_Jgmg5L.dll"))) continue;   // 排除自己
                    var dlls = Directory.GetFiles(Path.Combine(dir, "ModCode", "dll"), "MOD_*.dll");
                    if (dlls.Length == 0) continue;
                    if (!seen.Add(id)) continue;
                    into.Add(MakeItem(id, "game", "", "", desc));
                }
                catch { }
            }
        }

        private static void CollectMelonMods(List<JObject> into)
        {
            // 游戏根：Application.dataPath = <游戏>/GGBH_Data（MelonLoader 目录与它同级）
            string dataDir;
            try { dataDir = Application.dataPath; } catch { return; }
            if (string.IsNullOrEmpty(dataDir)) return;
            string gameRoot = Path.GetDirectoryName(dataDir.TrimEnd('/', '\\'));
            if (string.IsNullOrEmpty(gameRoot)) return;
            string modsDir = Path.Combine(gameRoot, "MelonLoader", "Mods");
            if (!Directory.Exists(modsDir)) return;
            foreach (var dll in Directory.GetFiles(modsDir, "*.dll"))
            {
                string name = Path.GetFileNameWithoutExtension(dll);
                if (name.IndexOf("AgentLoopBridge", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                if (name.IndexOf("Jgmg5L", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                string ver = "";
                try
                {
                    var fv = FileVersionInfo.GetVersionInfo(dll);
                    ver = (fv.FileVersion ?? fv.ProductVersion ?? "").Trim();
                    if (ver.Length > 32) ver = ver.Substring(0, 32);
                }
                catch { }
                into.Add(MakeItem(name, "melon", "", ver, "MelonLoader 插件"));
            }
        }

        private static JObject MakeItem(string name, string kind, string author, string version, string desc)
        {
            var o = new JObject { ["name"] = name };
            if (!string.IsNullOrEmpty(kind)) o["kind"] = kind;
            if (!string.IsNullOrEmpty(author)) o["author"] = author;
            if (!string.IsNullOrEmpty(version)) o["version"] = version;
            if (!string.IsNullOrEmpty(desc)) o["desc"] = desc;
            return o;
        }
    }
}
