/// <summary>
/// 「须知」面板的**卡片生成**（使用须知 / 更新公告的内容区）。
///
/// 为什么单独一个文件：这一半只依赖 Unity + `NoticeContentCore`/`Theme`，不碰 `g.ui`/`ModMain`，
/// 于是 AB 工程的编辑器预览脚本可以直接编译这一份真代码（连同 UiKit/ChatUiBuilder 的子集）
/// 渲染「有内容」的两页 —— 预制件里内容区是空的，只看预制件发现不了排版问题。
///
/// 版面常量与 NoticePanel 文件头那张图一一对应（改这里必须同步改图）：
///   窗口 720×640，内容左右各留 32 → 卡片宽 656。
/// </summary>
using UnityEngine;
using UnityEngine.UI;

using static AgentLoopBridge.UiKit;

namespace AgentLoopBridge
{
    internal static class NoticeCards
    {
        // ---- 版面常量 ----
        private const float PanelW = 720f;
        private const float PadX = 32f;          // 内容左右留白

        // ---- 文字规格（字号都是整数：Unity Text 只认 int）----
        private const int FsSectionTitle = 15;
        private const int FsBody = 14;
        private const int FsPill = 12;

        // ---- 卡片规格 ----
        private const float CardPad = 16f;
        private const float BarW = 3f;
        private const float BarGap = 12f;
        private const float CardGap = 10f;
        private const float ReleaseGap = 24f;
        private const float KeyCapW = 26f;
        private const float KeyCapH = 24f;
        private const float KeyCapGap = 10f;
        private const float ItemIndent = 20f;    // 公告条目给序号留的宽度（"1." 两位足够）

        private static float ContentW { get { return PanelW - PadX * 2f; } }

        /// <summary>按页签把内容填进 Content（`seenSeq` = 本次打开时刻的水位快照）。</summary>
        internal static void Fill(Transform content, int tab, int seenSeq)
        {
            if (content == null) return;
            if (tab == NoticeCore.TabUpdates) BuildReleases(content, seenSeq);
            else BuildGuide(content);
        }

        internal static void BuildGuide(Transform parent)
        {
            float w = ContentW;
            for (int i = 0; i < NoticeContentCore.Guide.Length; i++)
                MakeSectionCard(parent, NoticeContentCore.Guide[i], w);
        }

        internal static void BuildReleases(Transform parent, int seenSeq)
        {
            float w = ContentW;
            for (int i = 0; i < NoticeContentCore.Releases.Length; i++)
            {
                var rel = NoticeContentCore.Releases[i];
                if (i > 0) AddSpacer(parent, ReleaseGap - CardGap);   // VLG 已给了 CardGap
                MakeReleaseHeader(parent, rel, w, NoticeCore.IsNew(rel.Seq, seenSeq));
                for (int j = 0; j < rel.Items.Length; j++)
                    MakeItemCard(parent, j + 1, rel.Items[j], w);
            }
        }

        // ------------------------------------------------------------------
        // 卡片（高度按**实测文字**算：`Text.preferredHeight` 在宽度确定后就是准的）
        // ------------------------------------------------------------------

        /// <summary>「使用须知」的一节：青瓷竖条 + 标题（可带键帽）+ 正文。</summary>
        private static void MakeSectionCard(Transform parent, NoticeSection sec, float w)
        {
            float textW = w - CardPad * 2f - BarW - BarGap;
            bool hasCap = !string.IsNullOrEmpty(sec.KeyCap);
            float titleW = textW - (hasCap ? KeyCapW + KeyCapGap : 0f);

            var title = MakeText("Title", parent, sec.Title ?? "", FsSectionTitle, Theme.PaperInk,
                                 TextAnchor.UpperLeft, FontStyle.Bold);
            var trt = title.rectTransform;
            trt.sizeDelta = new Vector2(Mathf.Max(60f, titleW), 0f);
            float titleH = Mathf.Max(KeyCapH, title.preferredHeight);

            var body = MakeBodyText(parent, sec.Lines);
            var brt = body.rectTransform;
            brt.sizeDelta = new Vector2(textW, 0f);
            float bodyH = body.preferredHeight;

            float h = CardPad * 2f + titleH + 6f + bodyH;
            MakeCardShell(parent, w, h, out var inner);
            title.transform.SetParent(inner, false);
            Layout(trt, CardPad + BarW + BarGap + (hasCap ? KeyCapW + KeyCapGap : 0f), -CardPad,
                   Mathf.Max(60f, titleW), titleH);
            if (hasCap) MakeKeyCap(inner, sec.KeyCap, CardPad + BarW + BarGap, -CardPad, titleH);
            body.transform.SetParent(inner, false);
            Layout(brt, CardPad + BarW + BarGap, -(CardPad + titleH + 6f), textW, bodyH);
        }

        /// <summary>
        /// 「更新公告」的一条：`1. 正文`（编号与正文同为一行，工坊更新日志的写法）。
        ///
        /// 为什么不再给每条一个小标题：工坊那边就是"编号 + 一句话"，玩家读公告是**扫**不是读。
        /// 自己编一句短标题反而要求他两遍：先读标题、再读正文，才知道到底改了什么。
        /// </summary>
        private static void MakeItemCard(Transform parent, int index, string text, float w)
        {
            float textW = w - CardPad * 2f - BarW - BarGap - ItemIndent;
            if (textW < 80f) textW = 80f;    // 防呆：宽度算错时宁可窄，不要让 Text 宽度为负
            var body = MakeBodyText(parent, new[] { text });
            body.color = Theme.PaperInk;      // 公告正文用墨色（它本身就是那句"改了什么"）
            var brt = body.rectTransform;
            brt.sizeDelta = new Vector2(textW, 0f);
            float bodyH = body.preferredHeight;

            // 条目卡上下留白比段落卡窄（段落卡 CardPad=16 是给"一坨正文"留呼吸的；
            // 这里通常只有一行字，16+16 会让每张卡看着像空的，一屏也放不下几条）
            const float itemPad = 10f;
            float h = itemPad * 2f + bodyH;
            MakeCardShell(parent, w, h, out var inner);

            // 序号：与正文同一行起头（弱墨、等宽感靠两位数字自然对齐）
            var num = MakeText("Index", inner, index + ".", FsBody, Theme.PaperInkDim,
                               TextAnchor.UpperLeft, FontStyle.Normal);
            Layout(num.rectTransform, CardPad + BarW + BarGap, -itemPad, ItemIndent, bodyH);
            body.transform.SetParent(inner, false);
            Layout(brt, CardPad + BarW + BarGap + ItemIndent, -itemPad, textW, bodyH);
        }

        /// <summary>
        /// 版本组头：`更新于：10 月 23 日 下午 1:35` + `作者：iuuuuuu` +（新的）「新」标记。
        /// 两行都与工坊更新日志同字（用户 10-23 指定照那个格式）。
        /// </summary>
        private static void MakeReleaseHeader(Transform parent, NoticeRelease rel, float w, bool isNew)
        {
            // 两行（工坊更新日志就是"更新于 / 作者"两行）：各 20px 高 + 底部发丝线，
            // 行高必须 ≥ 40，否则第二行会溢出到下面第一张卡片上（无裁剪，会叠字）。
            const float rowH = 44f;
            const float lineH = 20f;
            var row = MakeRect("ReleaseHeader", parent);
            row.gameObject.AddComponent<CanvasRenderer>();
            var le = row.gameObject.AddComponent<LayoutElement>();
            le.preferredHeight = rowH;
            le.minHeight = rowH;

            var date = MakeText("Date", row,
                                "更新于：" + (rel.Date ?? ""), FsPill, Theme.PaperInkDim,
                                TextAnchor.MiddleLeft, FontStyle.Normal);
            Layout(date.rectTransform, 0f, 0f, w - 60f, lineH);

            if (isNew)
            {
                var tag = MakeRect("NewTag", row);
                tag.anchorMin = tag.anchorMax = new Vector2(1f, 1f);
                tag.pivot = new Vector2(1f, 0.5f);
                tag.sizeDelta = new Vector2(38f, 20f);
                tag.anchoredPosition = new Vector2(0f, -rowH * 0.5f);
                tag.gameObject.AddComponent<CanvasRenderer>();
                var timg = tag.gameObject.AddComponent<Image>();
                timg.sprite = ChatUiBuilder.MakeSlicedSprite(Theme.PaperAccent, 10, 4);
                timg.type = Image.Type.Sliced;
                timg.color = Color.white;
                timg.raycastTarget = false;
                var tl = MakeText("Label", tag, "新", 11, Color.white, TextAnchor.MiddleCenter, FontStyle.Bold);
                Stretch(tl.rectTransform, 2f, 0f, 2f, 0f);
            }

            var author = MakeText("Author", row,
                                  "作者：" + (rel.Author ?? ""), FsPill, Theme.PaperInkDim,
                                  TextAnchor.MiddleLeft, FontStyle.Normal);
            Layout(author.rectTransform, 0f, -lineH, w, lineH);

            // 组头下的发丝线（把版本头与它下面那串卡片绑成一组）
            var line = MakeRect("Line", row);
            line.anchorMin = new Vector2(0f, 0f);
            line.anchorMax = new Vector2(1f, 0f);
            line.pivot = new Vector2(0.5f, 0f);
            line.sizeDelta = new Vector2(0f, 1f);
            line.anchoredPosition = Vector2.zero;
            line.gameObject.AddComponent<CanvasRenderer>();
            var limg = line.gameObject.AddComponent<Image>();
            limg.color = Theme.PaperHairline;
            limg.raycastTarget = false;
        }

        /// <summary>
        /// 卡片外壳：外层 1px 发丝线（比内层大 1px）+ 内层纸白底 + 左侧青瓷竖条。
        /// 用两层 Image 而不是 `Outline` 组件：Outline 会把顶点翻四倍，且线宽随字号变化不稳。
        /// </summary>
        private static void MakeCardShell(Transform parent, float w, float h, out RectTransform inner)
        {
            var edge = MakeRect("CardEdge", parent);
            edge.gameObject.AddComponent<CanvasRenderer>();
            var edgeImg = edge.gameObject.AddComponent<Image>();
            edgeImg.sprite = ChatUiBuilder.MakeSlicedSprite(Theme.PaperHairline, 12, 4);
            edgeImg.type = Image.Type.Sliced;
            edgeImg.color = Color.white;
            edgeImg.raycastTarget = false;
            var edgeLe = edge.gameObject.AddComponent<LayoutElement>();
            edgeLe.preferredHeight = h;
            edgeLe.minHeight = h;
            edgeLe.flexibleWidth = 1f;

            inner = MakeRect("Card", edge);
            inner.anchorMin = Vector2.zero;
            inner.anchorMax = Vector2.one;
            inner.pivot = new Vector2(0.5f, 0.5f);
            inner.offsetMin = new Vector2(1f, 1f);
            inner.offsetMax = new Vector2(-1f, -1f);
            inner.gameObject.AddComponent<CanvasRenderer>();
            var bg = inner.gameObject.AddComponent<Image>();
            bg.sprite = ChatUiBuilder.MakeSlicedSprite(Theme.PaperCardBg, 12, 4);
            bg.type = Image.Type.Sliced;
            bg.color = Color.white;
            bg.raycastTarget = false;

            var bar = MakeRect("Bar", inner);
            bar.anchorMin = new Vector2(0f, 0f);
            bar.anchorMax = new Vector2(0f, 1f);
            bar.pivot = new Vector2(0f, 0.5f);
            bar.sizeDelta = new Vector2(BarW, -20f);
            bar.anchoredPosition = new Vector2(CardPad - 2f, 0f);
            bar.gameObject.AddComponent<CanvasRenderer>();
            var barImg = bar.gameObject.AddComponent<Image>();
            barImg.sprite = ChatUiBuilder.MakeSlicedSprite(Theme.PaperAccent, 6, 2);
            barImg.type = Image.Type.Sliced;
            barImg.color = Color.white;
            barImg.raycastTarget = false;
        }

        /// <summary>键帽（白底 + 1px 墨线圆角 + 青瓷字）——比"把字母加粗放大"更像键盘上的键。</summary>
        private static void MakeKeyCap(Transform parent, string key, float x, float y, float rowH)
        {
            var cap = MakeRect("KeyCap", parent);
            cap.anchorMin = cap.anchorMax = new Vector2(0f, 1f);
            cap.pivot = new Vector2(0f, 1f);
            cap.sizeDelta = new Vector2(KeyCapW, KeyCapH);
            cap.anchoredPosition = new Vector2(x, y - (rowH - KeyCapH) * 0.5f);
            cap.gameObject.AddComponent<CanvasRenderer>();
            var img = cap.gameObject.AddComponent<Image>();
            img.sprite = ChatUiBuilder.MakeSlicedSprite(Theme.PaperKeycapBg, 12, 4);
            img.type = Image.Type.Sliced;
            img.color = Color.white;
            img.raycastTarget = false;

            var stroke = MakeRect("Stroke", cap);
            Stretch(stroke);
            stroke.gameObject.AddComponent<CanvasRenderer>();
            var simg = stroke.gameObject.AddComponent<Image>();
            simg.sprite = ChatUiBuilder.MakeSlicedSprite(Theme.PaperInkDim, 12, 1);
            simg.type = Image.Type.Sliced;
            simg.color = new Color(1f, 1f, 1f, 0.55f);
            simg.raycastTarget = false;

            var label = MakeText("Label", stroke, key, 13, Theme.PaperAccent,
                                 TextAnchor.MiddleCenter, FontStyle.Bold);
            Stretch(label.rectTransform);
        }

        /// <summary>
        /// 一段正文。`lines` 的每一项是**一个自然段**，段之间空一行 —— 靠 `lineSpacing` 给的
        /// 行距只够分开"折行"，分不开"两条并列的步骤"：第一段（连不上怎么办）有五条动作，
        /// 挤成连续折行时玩家会以为是一句话没说完。
        /// </summary>
        private static Text MakeBodyText(Transform parent, string[] lines)
        {
            string s = "";
            if (lines != null)
            {
                for (int i = 0; i < lines.Length; i++)
                {
                    if (string.IsNullOrEmpty(lines[i])) continue;
                    if (s.Length > 0) s += "\n\n";      // 空一行 = 段落间隔
                    s += lines[i];
                }
            }
            var t = MakeText("Body", parent, s, FsBody, Theme.PaperInk, TextAnchor.UpperLeft, FontStyle.Normal);
            t.lineSpacing = 1.35f;      // 中文字密，1.35 比默认 1 好读（默认会把两行贴在一起）
            return t;
        }

        private static void AddSpacer(Transform parent, float h)
        {
            var sp = MakeRect("Spacer", parent);
            sp.gameObject.AddComponent<CanvasRenderer>();
            var le = sp.gameObject.AddComponent<LayoutElement>();
            le.preferredHeight = Mathf.Max(0f, h);
            le.minHeight = Mathf.Max(0f, h);
        }

        // ------------------------------------------------------------------
        // 小工具
        // ------------------------------------------------------------------


        /// <summary>左上角定位（本面板全用绝对坐标：尺寸固定，不做自适应）。</summary>
        private static void Layout(RectTransform rt, float x, float y, float w, float h)
        {
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0f, 1f);
            rt.sizeDelta = new Vector2(w, h);
            rt.anchoredPosition = new Vector2(x, y);
        }

        private static Text MakeText(string name, Transform parent, string text, int size,
                                     Color color, TextAnchor align, FontStyle style)
        {
            // 公告栏的皮肤：行距 1.2、关富文本（文案里的 <> 不许被当标签吞掉）、字号不四舍五入
            return UiKit.MakeText(name, parent, text, size, color, align, style,
                                  wrap: true, richText: false, lineSpacing: 1.2f, roundSize: false);
        }

    }
}
