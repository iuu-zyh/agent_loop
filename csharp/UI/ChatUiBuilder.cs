/// <summary>
/// 对话 UI 的**共享绘图工具**（预制体版专用）。
///
/// ★ 历史与现状：本文件原先叫「对话 UI 静态构建器」，含一个 `Build(Transform)` 用纯代码
///   搭出整棵 UGUI 树、返回 ChatWindowRefs —— 那是**代码版兜底链**，与 AB 预制体版并存，
///   造成同一套 UI 两处定义（改一处忘另一处，视觉就不对且不报错）。
///   代码版已整体删除：对话 UI 现在**只有** AB 预制体这一条路
///   （`AbChatPanel.CollectRefs` 从 UIChatAi.prefab 取节点）。
///
/// 保留下来的都是**预制体版仍在用**的共享件：
///   · `MakeSlicedSprite` / `MakeCircleSprite` —— 运行期生成九宫格/圆形贴图
///     （预制体里没有对应资源时，ToolPanel/NoticePanel/UnreadBanner 等调用）；
///   · `ResolveSharedFont` —— 全工程唯一的字体三级兜底入口。
///
/// 本文件仍然「只画图、不订阅事件、没有 Update、不知道 WsClient」。
/// 可点对象统一挂 UnityEngine.UI.Button，回调经 `ClickUtils` 三步写法。
/// </summary>
using System;
using UnityEngine;
using UnityEngine.Events;
using UnityEngine.UI;

using static AgentLoopBridge.UiKit;
namespace AgentLoopBridge
{
    public static class ChatUiBuilder
    {
        // ------------------------------------------------------------------
        // 工具（建节点/拉伸/设层/找节点 已收进 UI/UiKit.cs）
        // ------------------------------------------------------------------

        /// <summary>
        /// 字体三级兜底：① 捞游戏现成 Text 的字体（自带 CJK，最优）→ ② 动态 OS 字体 → ③ 内置 LegacyRuntime.ttf
        /// 结果缓存为静态字段，避免每帧/每模板克隆都重新查找。
        /// </summary>
        private static Font _sharedFont;
        private static Font _readableFallback;

        /// <summary>信息文字继承同一面板已验证的正文字体；旧模板或缺字才选 Windows 中文无衬线。
        /// 不先在整个场景捞任意 Text，否则可能捞中标题用的书法字体。</summary>
        public static Font ResolveReadableFont(Text bodySample)
        {
            if (bodySample != null && SupportsChinese(bodySample.font)) return bodySample.font;
            if (_readableFallback != null) return _readableFallback;
            foreach (string name in new[] { "Microsoft YaHei UI", "Microsoft YaHei", "DengXian", "SimHei" })
            {
                try
                {
                    Font candidate = Font.CreateDynamicFontFromOSFont(name, 20);
                    if (!SupportsChinese(candidate)) continue;
                    _readableFallback = candidate;
                    return candidate;
                }
                catch { }
            }
            return bodySample != null && bodySample.font != null ? bodySample.font : ResolveSharedFont();
        }

        private static bool SupportsChinese(Font font)
        {
            try { return font != null && font.HasCharacter('中') && font.HasCharacter('道') && font.HasCharacter('伴'); }
            catch { return false; }
        }

        /// <summary>只改这棵运行时文字树的字体；原有字号、颜色、粗细、折叠布局不动。</summary>
        public static void ApplyReadableFont(GameObject root, Font font)
        {
            if (root == null || font == null) return;
            var texts = root.GetComponentsInChildren<Text>(true);
            for (int i = 0; i < texts.Length; i++)
                if (texts[i] != null && texts[i].font != font) texts[i].font = font;
        }

        public static Font ResolveSharedFont()
        {
            if (_sharedFont != null) return _sharedFont;
            _sharedFont = ResolveCjkFont();
            // 把"到底用了哪一级"记下来（10-31）。**只打一次**（这里就是那个一次性入口）。
            //
            // 为什么必须留这一行：气泡的**行距观感取决于字体的基础行高**，而基础行高
            // = ascent+descent，**不等于 fontSize**。实测（19px）：
            //   SimHei   20（1.05×）  → lineSpacing=1.35 时行间空隙 = 字号的 53%
            //   MSYaHei  26（1.37×）  → 同样 1.35 时空隙 = 字号的 **95%**（行距翻倍）
            // 也就是说同一个 1.35 在两种字体上观感差一倍。三级兜底链每一级给的是不同字体，
            // 所以"玩家实际看到多松"必须能从这里读出来，否则调行距就是盲调。
            try
            {
                // 基础行高 = ascent+descent。API 有两个重载，取 CharacterInfo 那个
                // （out int 那个是"按字号取"的旧重载，签名对不上）。
                int baseLine = 0;
                if (_sharedFont != null)
                {
                    CharacterInfo ci;
                    if (_sharedFont.GetCharacterInfo('国', out ci))
                        baseLine = ci.maxY - ci.minY;   // 近似：字形框高（含 ascent 部分）
                }
                ModMain.P("[ChatUiBuilder] 共享字体 = 「" + (_sharedFont != null ? _sharedFont.name : "?")
                          + "」 dynamic=" + (_sharedFont != null && _sharedFont.dynamic)
                          + " 字形框高=" + baseLine
                          + " 行距=" + BubbleTextCore.BubbleLineSpacing
                          + " → 行盒 ≈ " + (baseLine * BubbleTextCore.BubbleLineSpacing).ToString("0.0"));
            }
            catch { /* 日志失败绝不能影响取字体 */ }
            return _sharedFont;
        }

        private static Font ResolveCjkFont()
        {
            try
            {
                var existing = UnityEngine.Object.FindObjectOfType<Text>();
                if (existing != null && existing.font != null)
                    return existing.font;
            }
            catch { }
            try
            {
                var osFont = Font.CreateDynamicFontFromOSFont("SimHei", 20);
                if (osFont != null) return osFont;
            }
            catch { }
            var legacy = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            if (legacy != null) return legacy;
            return Resources.GetBuiltinResource<Font>("Arial.ttf");
        }

        /// <summary>生成九宫格精灵：角部透明（圆角）、手工 border，Image.Sliced 使用（配置面板等兄弟构建器共用）</summary>
        internal static Sprite MakeSlicedSprite(Color fill, int size = 12, int border = 4)
        {
            // 防呆：不透明像素只存在于 border..size-border 的"十字"带，border ≥ size/2 时该带为空
            // → 整张纹理全被判成圆角 → 精灵全透明（通讯录透明背景/白卡隐形的根因）。钳到留 2px 十字。
            if (border > size / 2 - 1) border = size / 2 - 1;
            if (border < 1) border = 1;
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            tex.filterMode = FilterMode.Bilinear;
            tex.wrapMode = TextureWrapMode.Clamp;
            var colors = new Color[size * size];
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    bool inCorner = (x < border && y < border) || (x >= size - border && y < border) ||
                                    (x < border && y >= size - border) || (x >= size - border && y >= size - border);
                    colors[y * size + x] = inCorner ? Color.clear : fill;
                }
            }
            tex.SetPixels(colors);
            tex.Apply(false, true);
            return Sprite.Create(tex, new Rect(0f, 0f, size, size), new Vector2(0.5f, 0.5f),
                                 100f, 0, SpriteMeshType.FullRect, new Vector4(border, border, border, border));
        }

        /// <summary>
        /// 生成抗锯齿正圆精灵（头像 / 圆形按钮专用）。
        /// 九宫格圆角矩形拼小圆：切角硬边 + 多边形感，圆形一律走本方法——
        /// 按像素到圆心距离算 alpha，边缘 softness 像素平滑过渡。
        /// </summary>
        internal static Sprite MakeCircleSprite(Color fill, int size = 64, int softness = 2)
        {
            if (softness < 1) softness = 1;
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            tex.filterMode = FilterMode.Bilinear;
            tex.wrapMode = TextureWrapMode.Clamp;
            var colors = new Color[size * size];
            float r = size * 0.5f;
            float inner = r - softness;
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float dx = x + 0.5f - r;
                    float dy = y + 0.5f - r;
                    float d = Mathf.Sqrt(dx * dx + dy * dy);
                    float a = Mathf.Clamp01((inner - d) / softness);
                    colors[y * size + x] = new Color(fill.r, fill.g, fill.b, fill.a * a);
                }
            }
            tex.SetPixels(colors);
            tex.Apply(false, true);
            return Sprite.Create(tex, new Rect(0f, 0f, size, size), new Vector2(0.5f, 0.5f), 100f);
        }

        /// <summary>防御：场景没有 EventSystem 时补建一个（UI 点击/输入需要）</summary>
    }

    /// <summary>
    /// 按钮事件工具 —— 挂 UnityAction 的回调（ClickCatcher 退役后全项目唯一挂点）。
    ///
    /// 两环境编译分流（同一源码同时喂主工程/冒烟 + Unity 预览工程）：
    ///   - MELONLOADER（MelonLoader 0.5 / Unhollower）：UnityAction 是带 op_Implicit 的 class，
    ///     须「三步写法」 Action → UnityAction 隐式转换 → AddListener；直接 lambda 会 CS1660。
    ///   - 标准 Unity 编辑器：UnityAction 是真 C# delegate，System.Action 无隐式转换过去，
    ///     须 lambda／方法组直接转；三步写法反而 CS0029。
    /// 回调异常本地兜底日志（不依赖 ModMain）。
    /// </summary>
    public static class ClickUtils
    {
        /// <summary>先清空再挂（避免重复注入/历史回调残留）；action 为 null 只清空</summary>
        public static void Attach(Button button, System.Action action)
        {
            if (button == null) return;
            var self = button.onClick;
            self.RemoveAllListeners();
            if (action == null) return;
#if MELONLOADER
            // 三步写法：① lambda → Action  ② Action → UnityAction(隐式 op_Implicit)  ③ AddListener
            System.Action a = () => { try { action(); } catch (Exception e) { Log(e); } };
            UnityAction ua = a;
            self.AddListener(ua);
#else
            // 标准 Unity：lambda 直接转 UnityAction 委托
            self.AddListener(() => { try { action(); } catch (Exception e) { Log(e); } });
#endif
        }

        /// <summary>追加挂接（不清空既有监听，供克隆按钮保留游戏原回调的场景）</summary>
        public static void Append(Button button, System.Action action)
        {
            if (button == null || action == null) return;
#if MELONLOADER
            System.Action a = () => { try { action(); } catch (Exception e) { Log(e); } };
            UnityAction ua = a;
            button.onClick.AddListener(ua);
#else
            button.onClick.AddListener(() => { try { action(); } catch (Exception e) { Log(e); } });
#endif
        }

        /// <summary>本地日志：主工程与冒烟/Unity 预览工程均可链接编译的公共实现</summary>
        private static void Log(Exception e)
        {
            try { UnityEngine.Debug.Log("[ClickUtils] " + e.Message); }
            catch { try { Console.WriteLine("[ClickUtils] " + e.Message); } catch { } }
        }
    }

    /// <summary>
    /// 取 RectTransform 的唯一正确姿势（IL2CPP 铁律，勿绕过）。
    ///
    /// **禁止 `t.transform as RectTransform`**：本环境（MelonLoader + Il2CppInterop）里
    /// `GameObject.transform` 返回的托管包装器静态类型就是 `Transform`，向下转型
    /// `as RectTransform` **静默返回 null、不抛异常** —— 09-13 两次实机事故都栽在这：
    ///   ① HUD「传」钮未读红点从建不出来（`MapMainContactButton.BuildBadge` 第一行就退）；
    ///   ② 配置面板悬停气泡**一个都不出**（`HoverTip.Setup` 的 `_canvasRt` 恒 null →
    ///      `Update()` 第一行 `if (_canvasRt == null) return;` → 检测代码从未执行）。
    /// 正确取法 = `GetComponent&lt;RectTransform&gt;()`（原生查询，返回类型正确的包装器）。
    /// 本类即该铁律的唯一收口点；新代码一律走 `UiRects.Of(...)`。
    /// </summary>
    public static class UiRects
    {
        /// <summary>Transform → RectTransform（取不到返回 null）。</summary>
        public static RectTransform Of(Transform t)
        {
            if (t == null) return null;
            try { var rt = t.GetComponent<RectTransform>(); if (rt != null) return rt; } catch { }
            try { return t as RectTransform; } catch { }   // 兜底：别的运行环境下转型有效
            return null;
        }

        /// <summary>组件所在父节点 → RectTransform（登记整行悬停区之类用）。</summary>
        public static RectTransform ParentOf(Component c)
        {
            if (c == null) return null;
            try { return Of(c.transform.parent); } catch { return null; }
        }

        /// <summary>组件自身 → RectTransform。</summary>
        public static RectTransform SelfOf(Component c)
        {
            if (c == null) return null;
            try { return Of(c.transform); } catch { return null; }
        }
    }
}
