/// <summary>
/// 对话窗右侧「可做的事」侧边栏（10-19 用户需求；12-15 迁入预制件）。
///
/// ## 为什么要有它
///
/// 十个工具全在 `tools/schemas.py` 里，玩家**看不见**。他不知道这个 mod 能做什么，于是那些
/// 工具只能等着他碰巧说出某句恰好能触发的台词 —— 发现性为零。这个侧边栏把"能做的事"摆出来：
/// 一行 = 一句人话 + 它背后那个工具，点一下 = 说出那句话。
///
/// ## 三条设计定案（改这个文件之前先读）
///
/// ★ ① **外观在预制件，逻辑在代码。** 12-15 起，整棵侧边栏（`BG/ToolSidePanel`）连同顶栏
///   `BG/ToolBtn` 都在 `UIChatAi.prefab` 里（由 `scripts/dev/prefab_patch_chat_components.py`
///   补入，889 段）：底板/标题/关闭钮/滚动区/行与分组模板全部是资产里的节点与组件。
///   本文件只做**绑定**：`Bind(ChatWindowRefs, onClick)` 取引用、挂点击、把目录数据填进
///   `Templates/Row` 的克隆里。不再 `new GameObject`、不再克隆 ConfigBtn、不再手写颜色字号。
///
/// ★ ② **点击不是"执行"。** 十个工具的 description 里全写着「发起方恒为当前对话 NPC」——
///   工具是 NPC 的动作，不是玩家的按钮。这里只把一句话送进正常的玩家发言通道，
///   模型仍可以拒、可以讲条件、可以反问。这是**引导**，不是命令。
///
/// ★ ③ **两种点击语义，由 Python 下发的 `mode` 决定**（判定在 `ToolCatalogCore`）：
///   · `send` —— 台词直接发出去（走 `ChatPresenter.OnSubmitRequested` 同一条路：
///     时间戳、死者拦截、`TurnRegistry`、渲染闸全都不用复制一遍）。
///   · `fill` —— 台词**不发**，只填进输入框、光标停在空位，玩家补齐再按回车。
///     经济三件（赠送/买卖/索取）必属此类：它们要玩家说出具体要哪件东西，
///     没有一句预设台词能替他说。让模型自己猜 = 送错东西，比不让点更糟。
///
/// ## 数据从哪来
///
/// 目录的唯一真相是 Python 的 `tools/catalog.py`，经 `list_tools` RPC 下发（首次打开时拉一次，
/// 之后内存缓存 —— 缓存的是**数据本体** `_data`，宿主销毁重建时从它原地重画，不再发 RPC；
/// 只缓存"拉过没有"的布尔位会出 10-21 那个"第二次开窗空面板"的 bug）。
/// **C# 不认识任何工具名**，它只把 `{title, sub, mode, say}` 画成行。
/// 这样新加一个工具只需改 Python，不会出现"两个真相源"。
///
/// ## 版面（单位 = BG 的 1200×800 坐标系；数值同时写在预制件与下面的常量里）
///
/// <code>
///  BG 1200×800
///  ┌──────────────────────────────┬───────────┐
///  │ NpcInput     [工具][须知]…[✕] │ ← y 760~800（顶栏不压）
///  ├──────────────────────────────┼───────────┤
///  │                              │ 可做的事 ✕ │ ← 头 52
///  │        消息区                 ├───────────┤
///  │                              │ 分组标题   │
///  │                              │ 行…（滚动）│
///  ├──────────────────────────────┼───────────┤
///  │  输入框              [发送]   │           │
///  └──────────────────────────────┴───────────┘
///                                  └── 300 宽 ──┘  x: 900~1200, y: 0~760
/// </code>
///
/// 面板顶边**刻意停在 760**（顶栏下沿）而不是 800：顶栏那一排按钮是"窗口级"控件，
/// 让它们全程可点（尤其 ✕），比"面板盖住一切"安全 —— 面板一旦盖住 ✕，玩家就只能靠 ESC 退出。
/// </summary>
using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.UI;

using static AgentLoopBridge.UiKit;
namespace AgentLoopBridge
{
    /// <summary>右侧「可做的事」侧边栏。静态类：一棵树、一份缓存，随对话宿主生灭。</summary>
    internal static class ToolPanel
    {
        // ---- 版式常量（与预制件 `BG/ToolSidePanel` 逐项对应；改版式两边同步）----
        private const float PanelW = 300f;     // 面板宽 = BG 宽 1200 的四分之一（用户定的"右侧四分之一"）
        private const float TopInset = 40f;    // 顶边距 = BG 高 800 − 顶栏下沿 760
        private const float HeadH = 52f;       // 头部（标题 + ✕）
        private const float PadX = 10f;        // 左右内缩
        private const float PadB = 12f;        // 底部内缩
        private const float RowH = 54f;        // 一行目录项
        private const float GroupH = 30f;      // 分组标题
        private const float RowGap = 6f;       // 行间距

        // ---- 状态 ----
        private static GameObject _root;          // 面板根（BG/ToolSidePanel，预制件节点）
        private static GameObject _btn;           // 顶栏「工具」钮（BG/ToolBtn，预制件节点）
        private static RectTransform _content;    // 行容器（Scroll/Viewport/Content）
        private static ScrollRect _scroll;        // 滚动区（Scroll/ScrollRect）
        private static GameObject _rowTpl;        // 行模板（Templates/Row）
        private static GameObject _groupTpl;      // 分组标题模板（Templates/Group）
        private static bool _open;
        private static bool _hasData;             // 已经拿到过一次目录（不是"现在有行"——空目录也算拿到了）
        private static JObject _data;             // 上次拉回的目录本体（10-21）：**树随宿主死，数据不跟着死**

        /// <summary>顶栏那颗「工具」钮的宽度（与相邻按钮同节奏：64 宽、间距 8px）。</summary>
        private const float ToolBtnW = 64f;

        /// <summary>
        /// 顶栏那颗「工具」钮的 x（右锚点 = 右缘坐标）。**= 压缩键左缘再往左 8px**。
        ///
        /// ★ 10-19 实机纠正（用户截图实证「工具/删除重叠」）：第一版放在 ⚙ 左边 -107.8，
        ///   是因为把顶栏当成了「✕、设置、压缩」三颗 —— 实际是**五颗**（单聊可见四颗），
        ///   「删除」(-169.8~-105.8) 正好被盖住。完整序列（右缘坐标，右→左）：
        ///     ✕ -40 ／ 设置 -99.8 ／ 删除 -105.8 起步宽64 ⇒ 左缘 -169.8 ／
        ///     压缩 -177.8（右缘）⇒ 左缘 -241.8 ／ 拉人 -249.8 ／ 踢人 -321.8
        ///   ⇒ 工具钮右缘 = **-249.8**（预制件 `BG/ToolBtn` 的 m_AnchoredPosition.x 同值）。
        ///
        /// 为什么这个位置**永远安全**：拉人/踢人只在群聊可见（`SetRoomButtonsVisible`），
        /// 工具钮只在单聊可见 —— 两者**从不同屏**，压缩左边的这一格在两种模式下都是空的。
        /// </summary>
        private const float ToolBtnX = -249.8f;

        /// <summary>点了一行。`mode` = `send` / `fill`，`say` = 那句话（原样，含空位）。</summary>
        public static event Action<string, string> ItemChosen;

        /// <summary>面板此刻是否显示着（ESC 链与"关窗要收起"都用它）。</summary>
        public static bool IsOpen { get { return _open && Alive(_root) && _root.activeSelf; } }

        /// <summary>已经拉到过目录（true 时 `Toggle` 直接开，不再发 RPC）。</summary>
        public static bool HasData { get { return _hasData; } }

        /// <summary>面板树是否绑定到了活着的预制件节点（`ChatWindow.Init` 据此决定要不要告警）。
        /// 用 `Alive` 而不是 `!= null`：宿主被游戏销毁后静态引用是**僵尸**。</summary>
        public static bool HasPanel { get { return Alive(_root); } }

        /// <summary>顶栏那颗钮（群聊要藏、删除模式要藏）。僵尸引用返回 null。</summary>
        public static GameObject ButtonGo
        {
            get
            {
                if (Alive(_btn)) return _btn;
                _btn = null;
                return null;
            }
        }

        /// <summary>
        /// 僵尸守卫（`AbConfigPanel.IsAlive` 同款，真机教训）：面板挂在对话宿主 `BG` 下，
        /// 而宿主随**场景/存档**销毁 —— 销毁之后静态引用不再是 null，而是"看着还在、
        /// 实际节点已死"的僵尸：连 `== null` 判空都可能抛 `ObjectCollectedException`。
        ///
        /// 不守的后果：换一次存档之后，`Show()` 会对一个死节点 SetActive ——
        /// 要么抛异常、要么"静默成功"但屏幕上什么都不出现；后一种更要命，因为
        /// `_open` 会停在 true，ESC 链每次都先把那一击吞掉（表现成「ESC 不管用了」）。
        /// </summary>
        private static bool Alive(GameObject go)
        {
            if (go == null) return false;
            try { return go != null; }        // fake-null（已 Destroy）在这里变 false
            catch { return false; }          // GC 僵尸：判空即抛
        }

        /// <summary>组件版（`_content`/`_scroll` 是 Component，不是 GameObject）。同款僵尸守卫。</summary>
        private static bool Alive(Component c)
        {
            if (c == null) return false;
            try { return c != null; }
            catch { return false; }
        }

        // ------------------------------------------------------------------
        // 绑定（幂等：宿主重建后重新取预制件节点；不建任何节点）
        // ------------------------------------------------------------------

        /// <summary>把预制件里的侧边栏节点与代码接起来（**只绑定，不建树**）。
        /// `refs` = `AbChatPanel.CollectRefs` 组装的引用包；`onClick` = 顶栏「工具」钮的回调
        /// （由 `ChatWindow` 转成 `ToolsClicked` 事件）。失败只记一行日志，绝不影响开窗。</summary>
        public static void Bind(ChatWindowRefs refs, Action onClick)
        {
            try
            {
                if (refs == null || refs.Window == null)
                {
                    Log("Bind: BG 为空，侧边栏不绑定（预制件缺 BG？）");
                    return;
                }
                if (Alive(_root))
                {
                    // 宿主还在（同一棵树）：回调可能随宿主重建换了一份，重挂一次即可
                    if (_root == refs.ToolPanel)
                    {
                        AttachHandlers(refs, onClick);
                        return;
                    }
                }
                _root = refs.ToolPanel;
                _btn = refs.ToolButton;
                _content = refs.ToolPanelContent;
                _scroll = refs.ToolPanelScroll;
                _rowTpl = refs.ToolRowTemplate;
                _groupTpl = refs.ToolGroupTemplate;
                _open = false;                     // 预制件出厂隐藏，状态位跟齐
                if (!Alive(_root) || !Alive(_content))
                {
                    Log("Bind: 预制件缺 BG/ToolSidePanel（或 Content）→ 侧边栏不可用");
                    _root = null;
                    _btn = null;
                    _content = null;
                    _scroll = null;
                    _rowTpl = null;
                    _groupTpl = null;
                    UiKit.AuditSoon(refs.Window, "ToolPanel");
                    return;
                }
                if (_root.activeSelf) _root.SetActive(false);
                AttachHandlers(refs, onClick);
                // ★ 10-21 实机 bug（用户截图：第二次开窗面板只剩头部，行全空）：
                //   游戏 `CloseUI` 会**销毁**对话宿主（Player.log 实证：每次重开都有一行
                //   "创建宿主"），整棵预制件随实例重建；行是在 `SetData` 里画的，
                //   新实例只有模板。而 `_hasData` 活在静态字段里**不跟着树死**
                //   ⇒ `OnToolsClicked` 永远走 `HasData → Show()` 快路径，再也不会补画行。
                //   修法：目录本体缓存于 `_data`（见 `SetData`），重绑后**原地重画**——
                //   既不出空面板，也保住"一个世界只拉一次 RPC"的原设计（见文件头"数据从哪来"）。
                if (_data != null) SetData(_data);
                if (_rowTpl == null || _groupTpl == null)
                    Log("Bind: 预制件缺行/分组模板（Templates/Row 或 Templates/Group）→ 目录会画成空面板");
                Log("侧边栏已绑定 宽=" + PanelW + " 高=" + (800f - TopInset) +
                    " 工具钮 x=" + ToolBtnX + (_data != null ? " + 目录已从缓存重画" : ""));
            }
            catch (Exception e)
            {
                Log("Bind 失败（侧边栏不可用，其余功能一字不变）: " + e.Message);
                _root = null;
                if (refs != null) UiKit.AuditSoon(refs.Window, "ToolPanel");
            }
        }

        /// <summary>给预制件里的按钮挂回调（IL2CPP 走 `ClickUtils.Attach` 三步写法）。</summary>
        private static void AttachHandlers(ChatWindowRefs refs, Action onClick)
        {
            if (refs == null) return;
            var toolBtn = refs.ToolButton != null ? refs.ToolButton.GetComponent<Button>() : null;
            if (toolBtn != null) ClickUtils.Attach(toolBtn, onClick);
            if (refs.ToolPanelClose != null) ClickUtils.Attach(refs.ToolPanelClose, Hide);
            if (refs.ToolPanel != null)
            {
                var content = refs.ToolPanelContent;
                var scroll = refs.ToolPanelScroll;
                if (scroll != null && content != null) scroll.content = content;
            }
        }

        // ------------------------------------------------------------------
        // 数据（`list_tools` 的 response.data）
        // ------------------------------------------------------------------

        /// <summary>把目录画成行（克隆预制件里的 `Templates/Row` / `Templates/Group`）。
        /// 可重复调用（整体重建）。目录为空也只记一行 —— 空面板比"没反应"诚实。</summary>
        public static void SetData(JObject data)
        {
            try
            {
                // ★ 先缓存、后画图（10-21）：RPC 回包时宿主可能已被游戏销毁（关窗落在 8s 超时内），
                //   树死了数据不该跟着丢——存进 `_data`，下次 `Bind` 重建新树时原地重画。
                _data = data;
                _hasData = true;
                if (_root == null || _content == null) return;   // 树不在/已僵尸：只缓存不画
                ClearRows();

                var groups = data != null ? data["groups"] as JArray : null;
                if (groups == null || groups.Count == 0)
                {
                    Log("SetData: 目录为空（Python 侧 list_tools 回了空表）");
                    return;
                }
                int made = 0;
                for (int gi = 0; gi < groups.Count; gi++)
                {
                    var g = groups[gi] as JObject;
                    if (g == null) continue;
                    string gtitle = Str(g["title"]);
                    if (gtitle.Length > 0) MakeGroupHeader(gtitle);
                    var items = g["items"] as JArray;
                    if (items == null) continue;
                    for (int i = 0; i < items.Count; i++)
                    {
                        var it = items[i] as JObject;
                        if (it == null) continue;
                        MakeRow(Str(it["title"]), Str(it["sub"]), Str(it["mode"]), Str(it["say"]));
                        made++;
                    }
                }
                Log("侧边栏目录已就绪：" + groups.Count + " 组 / " + made + " 条");
            }
            catch (Exception e)
            {
                Log("SetData 失败: " + e.Message);
            }
        }

        private static void MakeGroupHeader(string text)
        {
            if (!Alive(_content) || _groupTpl == null) return;
            var go = TemplateUtils.Instantiate(_groupTpl, _content);
            if (go == null) return;
            go.name = "Group";
            var t = go.GetComponent<Text>();
            if (t != null) t.text = text ?? "";
        }

        private static void MakeRow(string title, string sub, string mode, string say)
        {
            if (!Alive(_content) || _rowTpl == null) return;
            bool fill = ToolCatalogCore.IsFill(mode, say);
            var rowGo = TemplateUtils.Instantiate(_rowTpl, _content);
            if (rowGo == null) return;
            rowGo.name = "Row";

            // 模板里三个子节点固定：Title（做什么）/ Sub（背后是哪个工具）/ FillMark（填空型标记）
            var titleT = rowGo.transform.Find("Title");
            if (titleT != null)
            {
                var t = titleT.GetComponent<Text>();
                if (t != null) t.text = title ?? "";
            }
            var subT = rowGo.transform.Find("Sub");
            if (subT != null)
            {
                var t = subT.GetComponent<Text>();
                if (t != null)
                {
                    t.text = sub ?? "";
                    bool showSub = !string.IsNullOrEmpty(sub);
                    if (subT.gameObject.activeSelf != showSub) subT.gameObject.SetActive(showSub);
                }
            }
            var mark = rowGo.transform.Find("FillMark");
            if (mark != null && mark.gameObject.activeSelf != fill) mark.gameObject.SetActive(fill);

            string m = mode, s = say;
            var btn = rowGo.GetComponent<Button>();
            if (btn != null)
            {
                ClickUtils.Attach(btn, () =>
                {
                    // 先收起再抛：面板不收起的话，玩家看不到自己那句话落地（`fill` 型更看不到输入框）
                    Hide();
                    var h = ItemChosen;
                    if (h != null) h(m, s);
                });
            }
        }

        private static void ClearRows()
        {
            if (!Alive(_content)) return;
            var kids = new List<Transform>();
            for (int i = 0; i < _content.childCount; i++) kids.Add(_content.GetChild(i));
            for (int i = 0; i < kids.Count; i++)
            {
                if (kids[i] == null) continue;
                // 先摘父级再销毁：Destroy 要到帧末才生效，不摘的话同帧重建会算出双倍高度
                kids[i].SetParent(null, false);
                UnityEngine.Object.Destroy(kids[i].gameObject);
            }
        }

        // ------------------------------------------------------------------
        // 显隐
        // ------------------------------------------------------------------

        public static void Toggle()
        {
            if (IsOpen) Hide(); else Show();
        }

        public static void Show()
        {
            if (!Alive(_root)) { Log("Show: 面板尚未绑定（预制件缺 BG/ToolSidePanel？）"); return; }
            _root.SetActive(true);
            _root.transform.SetAsLastSibling();   // 每次开都置顶：别被后建的行/预览条压住
            _open = true;
            if (Alive(_scroll) && Alive(_content))
            {
                // 回到顶部：目录是"从看开始"排的，每次开都从头读
                try { _scroll.verticalNormalizedPosition = 1f; } catch { }
            }
            Log("侧边栏打开");
        }

        public static void Hide()
        {
            if (Alive(_root) && _root.activeSelf) _root.SetActive(false);
            _open = false;
        }

        /// <summary>宿主换人/换档/关窗时调：收起面板（同一存档内关窗再开仍可复用同一预制件节点）。</summary>
        public static void Reset()
        {
            Hide();
        }

        /// <summary>
        /// 换存档：清掉静态引用（**不 Destroy** —— 预制件节点已随场景没了）。
        ///
        /// 与 `Reset()` 的区别就是这一点：只 `Hide()` 的话，静态引用会指向已销毁的僵尸节点，
        /// 新档里 `Bind` 看到 `_root != null` 会以为"宿主还在"直接 return ⇒
        /// **面板永远不会重新绑定**，而日志里一句都不打（只有 `HasPanel` 恒 false 这条线索）。
        /// 同款处理见 `BigPortrait.ResetForWorld` / `PortraitCache.ResetForWorld`。
        /// </summary>
        public static void ResetForWorld()
        {
            try { Hide(); } catch { }
            _root = null;
            _btn = null;
            _content = null;
            _scroll = null;
            _rowTpl = null;
            _groupTpl = null;
            _open = false;
            // 目录缓存一并作废：新存档可能换了工具集（版本升级后旧目录也不该继续用）
            _hasData = false;
            _data = null;
            Log("换存档：侧边栏引用已清（下次开窗重绑）");
        }

        /// <summary>目录缓存作废（Python 重启 / 换存档后工具表可能变了）：下一次打开重新拉。</summary>
        public static void Invalidate()
        {
            _hasData = false;
            _data = null;
            ClearRows();
        }

        /// <summary>诊断用：一眼看出面板到底绑没绑、开没开、有几行、数据缓存有没有。</summary>
        public static string Status()
        {
            int n = Alive(_content) ? _content.childCount : -1;
            return "root=" + (Alive(_root) ? (_root.activeSelf ? "on" : "off") : "无") +
                   " 行=" + n + " 有目录=" + _hasData + " 缓存=" + (_data != null ? "有" : "无") +
                   " 开=" + _open;
        }

        private static string Str(JToken t)
        {
            if (t == null) return "";
            try { return ((string)t) ?? ""; } catch { return ""; }
        }

        private static void Log(string msg)
        {
            try { ModMain.P("[ToolPanel] " + msg); } catch { }
        }
    }
}
