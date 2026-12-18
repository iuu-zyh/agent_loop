/// <summary>
/// 输入框上方的**图片附件预览条**（用户要求：「否则根本不知道有没有上传图片」）。
///
/// 为什么需要它：图片走「路径」通道，而**路径从 09-22 起不再写进输入框**（一串 `C:\...\xxx.png`
/// 摆在那里很难看，玩家也不需要看见）。剪贴板截图又落 `%TEMP%` 临时件，连文件名都没意义。
/// **这条预览就是「到底附上了没有」的唯一可视反馈** —— 所以每格右上角带了个 ✕：
/// 内存态的待附图没有文本可删，取消必须有入口。
///
/// 布局契约（二次修正，用户明确三条）：
///   · **左对齐**，不居中；
///   · **多图从左到右**依次排列；
///   · **不要任何染色/滤镜**，缩略图原样显示。
///
/// 实现要点（12-15 起外观全部在预制件）：
///   · **预制件节点**：`BG/Input/AttachPreview`（自带 `LayoutElement.ignoreLayout = true`
///     与隐藏的 `Thumb` 模板）由 `prefab_patch_chat_components.py` 补入。父级是 LayoutGroup，
///     `ignoreLayout` 让布局组跳过它，原布局零扰动。代码只做绑定 + 克隆 `Thumb` + 贴纹理。
///   · **容器与输入框同级**：预览容器与输入框同锚点/同宽度，左对齐自然成立；
///     格子以 pivot.x=0 从容器左缘依次排开 ⇒ 从左到右。
///   · **绘制顺序**：Unity UI 里**子节点画在父节点之上**。首版把描边做成 cell 的子节点，
///     结果那层半透明描边**整个盖住了缩略图**，实机表现为"整张图蒙了一层绿"
///     （用户反馈"绿色滤镜很丑"）。现结构改为：cell（空壳）→ 兄弟 Border（先画）+ Photo
///     （后画），描边只在照片外沿露出 2px。✕ 是 cell 的**第三个兄弟**，最后画 ⇒ 盖在照片上。
///   · **只在附件集合变化时重建**（调用方给键 = 输入文本 + 待附图，见 ChatPresenter.PreviewKey）：
///     解码整图不便宜，绝不能每帧跑。
///   · 全函数 try/catch + 失败静默降级：预览挂掉不该影响发图。
///   · 仅 Unity 主线程调用。
/// </summary>
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace AgentLoopBridge
{
    internal static class ImageAttachPreview
    {
        private const int ThumbSide = 72;      // 缩略图边长（px）
        private const int ThumbPad = 6;        // 缩略图间距
        private const int DecodeSide = 160;    // 解码边长（> ThumbSide，留缩放余量）
        private const float Gap = 8f;          // 与输入框的垂直间距

        private static GameObject _root;
        private static GameObject _thumbTpl;
        private static readonly List<Texture2D> _texs = new List<Texture2D>();
        private static string _key;            // 当前显示的路径集合指纹（去重用）

        /// <summary>绑定预制件里的预览条（`ChatWindowRefs.AttachPreview`/`AttachThumbTemplate`）。
        /// 幂等；节点缺失时记日志并保持不可用。由 `ChatWindow.Init` 在开窗装配时调用。</summary>
        public static void Bind(ChatWindowRefs refs)
        {
            try
            {
                _root = refs != null ? refs.AttachPreview : null;
                _thumbTpl = refs != null ? refs.AttachThumbTemplate : null;
                _texs.Clear();
                _key = null;
                if (_root != null && _root.activeSelf) _root.SetActive(false);
                if (_thumbTpl != null && _thumbTpl.activeSelf) _thumbTpl.SetActive(false);
                if (_root == null || _thumbTpl == null)
                    ModMain.P("[ImageInput] 预制件缺 BG/Input/AttachPreview（或 Thumb 模板）→ 附件预览不可用");
            }
            catch (Exception e)
            {
                try { ModMain.P("[ImageInput] 预览绑定失败: " + e.Message); } catch { }
                _root = null;
                _thumbTpl = null;
            }
        }

        /// <summary>显示/刷新预览。paths 为空 → 隐藏。key 由调用方给（= 输入框文本 + 待附图集合，
        /// 见 ChatPresenter.PreviewKey），与上次相同则**直接返回**（避免重复解码）。
        /// onRemove 非空时给每格挂一个 ✕（路径不进输入框之后，这是取消这张图的唯一入口）。</summary>
        public static void Sync(InputField input, string key, List<string> paths, int maxCount,
                                Action<string> onRemove = null)
        {
            try
            {
                if (string.IsNullOrEmpty(key) || paths == null || paths.Count == 0)
                {
                    if (_root != null) Hide();
                    _key = null;
                    return;
                }
                if (key == _key && _root != null && _root.activeSelf) return;   // 没变，不重建
                ClearThumbs();
                _key = key;
                if (input == null || _root == null || _thumbTpl == null) return;
                var irt = input.GetComponent<RectTransform>();
                if (irt == null || irt.parent == null) return;

                int n = Mathf.Min(paths.Count, Mathf.Max(1, maxCount));
                float rowW = n * ThumbSide + (n - 1) * ThumbPad;

                // 预制件里的容器挂在 `BG/Input` 下（输入框的同级）。先让它的锚点与输入框一致，
                // 保证"容器左缘 = 输入框左缘"（左对齐）；宽度由上面的 n 决定摆放，不改 Rect。
                var rt = UiRects.Of(_root.transform);
                if (rt == null) return;
                rt.anchorMin = irt.anchorMin;
                rt.anchorMax = irt.anchorMax;
                rt.pivot = irt.pivot;
                rt.sizeDelta = new Vector2(irt.sizeDelta.x, ThumbSide);
                float py = irt.pivot.y;
                rt.anchoredPosition = new Vector2(irt.anchoredPosition.x,
                    irt.anchoredPosition.y + irt.rect.height * (1f - py) + Gap + ThumbSide * py);
                _root.transform.SetAsLastSibling();          // 画在输入框之上
                if (!_root.activeSelf) _root.SetActive(true);

                int made = 0;
                for (int i = 0; i < paths.Count && made < n; i++)
                {
                    int sw, sh;
                    var tex = ImageInput.LoadThumb(paths[i], DecodeSide, out sw, out sh);
                    if (tex == null) continue;
                    _texs.Add(tex);
                    MakeCell(rt, tex, made, paths[i], onRemove);   // made 即序号 ⇒ 从左到右
                    made++;
                }
                if (made == 0) { Hide(); _key = null; }
                else
                {
                    // 连位置一起打：预览"日志说有、屏幕上没看到"时，靠这行能区分是没建还是建歪了
                    try
                    {
                        ModMain.P("[ImageInput] 预览 " + made + " 张（输入框上方·左对齐）pos=" +
                                  rt.anchoredPosition.x.ToString("F0") + "," + rt.anchoredPosition.y.ToString("F0") +
                                  " 行宽=" + rowW.ToString("F0") + " 父=" + rt.parent.name +
                                  " 框高=" + irt.rect.height.ToString("F0") + " pivot=" + py.ToString("F1"));
                    }
                    catch { }
                }
            }
            catch (Exception e)
            {
                try { ModMain.P("[ImageInput] 预览构建失败: " + e.Message); } catch { }
                Hide();
            }
        }

        /// <summary>
        /// 一格缩略图：克隆预制件 `Thumb` 模板（内部已是三个兄弟顺序：Border 先画、Photo 后画、
        /// Remove 最后画 —— 见模板结构），只贴纹理、改位置、挂 ✕ 回调。
        /// </summary>
        private static void MakeCell(RectTransform parent, Texture2D tex, int index,
                                     string path, Action<string> onRemove)
        {
            if (_thumbTpl == null) return;
            var cell = TemplateUtils.Instantiate(_thumbTpl, parent);
            if (cell == null) return;
            cell.name = "Thumb" + index;
            var crt = UiRects.Of(cell.transform);
            if (crt != null)
            {
                crt.anchorMin = crt.anchorMax = new Vector2(0f, 0.5f);   // 贴容器左缘
                crt.pivot = new Vector2(0f, 0.5f);                       // pivot.x=0 ⇒ 从左到右依次排
                crt.sizeDelta = new Vector2(ThumbSide, ThumbSide);
                crt.anchoredPosition = new Vector2(index * (ThumbSide + ThumbPad), 0f);
            }

            // ② 照片：原样显示，不做任何染色
            var photoT = cell.transform.Find("Photo");
            var raw = photoT != null ? photoT.GetComponent<RawImage>() : null;
            if (raw != null)
            {
                raw.texture = tex;
                raw.color = Color.white;      // ★ 必须显式给白：非白会当整体染色
                raw.raycastTarget = false;
            }

            // ③ ✕（待附图只活在内存里，输入框没有文本可删，取消只有这一个入口）
            var rmT = cell.transform.Find("Remove");
            if (onRemove == null || string.IsNullOrEmpty(path)) return;
            if (rmT == null) return;
            if (!rmT.gameObject.activeSelf) rmT.gameObject.SetActive(true);
            var btn = rmT.GetComponent<Button>();
            if (btn != null)
            {
                ClickUtils.Attach(btn, () => onRemove(path));
            }
        }

        /// <summary>隐藏预览并销毁克隆出来的格子与纹理（纹理是我们 new 的，必须自己 Destroy）。
        /// 预制件根节点只隐藏，不 Destroy。</summary>
        public static void Hide()
        {
            ClearThumbs();
            try { if (_root != null && _root.activeSelf) _root.SetActive(false); } catch { }
        }

        private static void ClearThumbs()
        {
            if (_root != null)
            {
                var kids = new List<Transform>();
                for (int i = 0; i < _root.transform.childCount; i++)
                {
                    var k = _root.transform.GetChild(i);
                    if (k == null) continue;
                    if (_thumbTpl != null && k.gameObject == _thumbTpl) continue;
                    kids.Add(k);
                }
                for (int i = 0; i < kids.Count; i++)
                {
                    try { kids[i].SetParent(null, false); UnityEngine.Object.Destroy(kids[i].gameObject); } catch { }
                }
            }
            for (int i = 0; i < _texs.Count; i++)
            {
                try { if (_texs[i] != null) UnityEngine.Object.Destroy(_texs[i]); } catch { }
            }
            _texs.Clear();
        }
    }
}
