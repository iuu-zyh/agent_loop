/// <summary>
/// ModIntelPanel —— 设置面板里的「模组情报」侧边栏（12-11）。
///
/// 承载四件事（用户点名）：开关（默认关）、打开时的 token 消耗确认卡、
/// 扫描进度条、已读模组列表（可收缩侧栏，点击看详情）。
///
/// ## 为什么是 BG 内运行时覆盖层，而不是预制件加行/加页
/// 配置页是预制件绝对定位（加行要重排其后所有行 + 重打 AB —— 本机没有编辑器工程），
/// 页签机制是硬编码二页互斥。覆盖层零预制件改动，先例：MentionPickPanel /
/// NoticeButton 的标题钮克隆。★ 全程不用 ScrollRect+RectMask2D（12-10 实机定案：
/// 运行时新建的该链在本游戏不渲染）——列表手动摆位，超过 12 条给"更多"注记。
///
/// ## 开关语义
/// 开 → 先弹确认卡（明说会多耗 token），确认才写 config（`ui.read_other_mods`）
/// 并立刻扫描；Python 侧 ChatHub 在 set_config 后同步 `enabled`，下一个回合的
/// 「模组志」段与查询工具即放行。关 → 只写 config，数据留在盘上（重开不重扫）。
///
/// ## 程序性改 isOn 必须 `_suppressToggle`
/// Unity Toggle 的 onValueChanged 分不清"玩家点的"还是"代码回填的"——
/// get_config 回填若触发回调，会凭空弹一次确认卡。
/// </summary>
using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.UI;

namespace AgentLoopBridge
{
    internal static class ModIntelPanel
    {
        private static readonly Color Ink = new Color(0.141f, 0.157f, 0.176f, 1f);
        private static readonly Color Sub = new Color(0.447f, 0.478f, 0.514f, 1f);
        private static readonly Color Faint = new Color(0.604f, 0.631f, 0.663f, 1f);
        private static readonly Color Green = new Color(0f, 0.788f, 0.682f, 1f);
        private static readonly Color CardBg = Color.white;
        private static readonly Color TrackBg = new Color(0.925f, 0.937f, 0.949f, 1f);
        private static readonly Color Warn = new Color(0.95f, 0.80f, 0.45f, 1f);

        private const float W = 320f;          // 侧栏宽（12-11 两轮加宽，配合 1080 窗口）
        private const int ListCap = 12;        // 无滚动渲染上限（超出给注记）

        private static GameObject _side;       // 侧栏根（收缩=隐藏）
        private static Toggle _toggle;
        private static Button[] _visBtns;
        private static JObject _curDetail;
        private static bool _suppressToggle;
        private static UnityEngine.Events.UnityAction<bool> _toggleAction;
        private static GameObject _confirmGo, _progressGo, _listGo, _detailGo;
        private static Text _statusText, _progressText;
        private static Image _progressFill;
        private static Text _detailText;
        private static WsClient _ws;
        private static bool _open;
        private static readonly List<JObject> _mods = new List<JObject>();
        // 分页（12-11 用户要"能往下滑"）：运行时 ScrollRect 在本游戏不渲染（12-10 定案），
        // 用"上一页/下一页"按钮达到同一目的，零渲染风险。
        private static int _page;
        private static Text _pageText;
        private const int PageSize = 12;

        /// <summary>装配（幂等）：在配置面板 BG 上建侧栏 + 标题栏开合按钮。</summary>
        public static void Ensure(RectTransform bg, WsClient ws)
        {
            if (bg == null) return;
            _ws = ws;
            if (_side != null) return;
            try
            {
                BuildSide(bg);
                BuildOpenButton(bg);
            }
            catch (Exception e)
            {
                ModMain.P("[ModIntel] 侧栏装配失败（功能不可达，其余面板照常）: " + e.Message);
            }
        }

        public static void Close()
        {
            _open = false;
            if (_side != null) _side.SetActive(false);
        }

        // ------------------------------------------------------------------ 建树

        private static void BuildSide(RectTransform bg)
        {
            var side = UiKit.MakeImage("ModIntelSide", bg,
                ChatUiBuilder.MakeSlicedSprite(CardBg, 14, 6), CardBg, Image.Type.Sliced);
            side.anchorMin = new Vector2(1f, 0f); side.anchorMax = new Vector2(1f, 1f);
            side.pivot = new Vector2(1f, 0.5f);
            side.sizeDelta = new Vector2(W, -58f);
            side.anchoredPosition = new Vector2(-6f, 0f);
            _side = side.gameObject;
            side.gameObject.SetActive(false);

            // 标题行
            var title = UiKit.MakeText("Title", side, "模组情报", 18f, Ink, TextAnchor.MiddleLeft);
            title.fontStyle = FontStyle.Bold;
            Layout(UiRects.SelfOf(title), 14f, -8f, W - 70f, 30f);
            var close = MakeButton("CloseSide", side, "收起", Faint, 60f);
            Layout(UiRects.SelfOf(close.GetComponent<Image>()), W - 76f, -10f, 62f, 26f);
            ClickUtils.Attach(close, delegate { Close(); });

            // 开关行（自制 Toggle，配方同 ConfigUiBuilder.MakeToggleRow）
            var row = UiKit.MakeRect("ToggleRow", side);
            Layout(row, 14f, -44f, W - 28f, 34f);
            var lbl = UiKit.MakeText("Label", row, "读取其他模组信息", 15f, Ink, TextAnchor.MiddleLeft, wrap: false);
            var lr = UiRects.SelfOf(lbl);
            lr.anchorMin = Vector2.zero; lr.anchorMax = new Vector2(1f, 1f);
            lr.offsetMin = Vector2.zero; lr.offsetMax = new Vector2(-70f, 0f);
            var tbg = UiKit.MakeImage("ToggleBg", row,
                ChatUiBuilder.MakeSlicedSprite(TrackBg, 8, 3), Color.white, Image.Type.Sliced);
            var tbr = UiRects.SelfOf(tbg.GetComponent<Image>());
            tbr.anchorMin = new Vector2(1f, 0f); tbr.anchorMax = new Vector2(1f, 1f);
            tbr.pivot = new Vector2(1f, 0.5f);
            tbr.sizeDelta = new Vector2(56f, 0f);
            tbr.anchoredPosition = Vector2.zero;
            var chk = UiKit.MakeImage("Checkmark", tbg.transform,
                ChatUiBuilder.MakeSlicedSprite(Green, 8, 3), Green, Image.Type.Sliced);
            UiKit.Stretch(chk, 3f, 3f, 3f, 3f);
            _toggle = tbg.gameObject.AddComponent<Toggle>();
            _toggle.targetGraphic = tbg.GetComponent<Image>();
            _toggle.graphic = chk.GetComponent<Image>();
            // IL2CPP：lambda 直转 UnityEvent 不可靠（ConfigPresenter 同款纪律），
            // 先转存 Action<bool> 再隐式转 UnityAction<bool>。
            System.Action<bool> act = delegate (bool on)
            {
                if (_suppressToggle) return;
                if (on) ShowConfirm();
                else SendEnabled(false);
            };
            UnityEngine.Events.UnityAction<bool> ua = act;
            _toggleAction = ua;
            _toggle.onValueChanged.AddListener(ua);

            // 状态行
            _statusText = UiKit.MakeText("Status", side,
                "关闭中：AI 不会知道其他模组的存在。", 12f, Faint, TextAnchor.UpperLeft);
            Layout(UiRects.SelfOf(_statusText), 14f, -80f, W - 28f, 34f);

            // 确认卡（盖住开关下方区域）
            _confirmGo = UiKit.MakeImage("ConfirmCard", side,
                ChatUiBuilder.MakeSlicedSprite(TrackBg, 12, 5), TrackBg, Image.Type.Sliced).gameObject;
            Layout(UiRects.SelfOf(_confirmGo.GetComponent<Image>()), 10f, -118f, W - 20f, 132f);
            var ctext = UiKit.MakeText("Tip", _confirmGo.transform,
                "开启后 AI 会知道这些「外来造物」的存在，每回合可能多消耗约 3~8% 的 token。\n确认开启并开始读取？",
                12f, Ink, TextAnchor.UpperLeft);
            UiKit.Stretch(UiRects.SelfOf(ctext), 12f, 44f, 12f, 8f);
            var yes = MakeButton("Yes", _confirmGo.transform, "确认开启", Green, Color.white, 108f);
            Layout(UiRects.SelfOf(yes.GetComponent<Image>()), 14f, -126f, 108f, 30f);
            var no = MakeButton("No", _confirmGo.transform, "取消", TrackBg, Sub, 84f);
            Layout(UiRects.SelfOf(no.GetComponent<Image>()), W - 108f, -126f, 84f, 30f);
            ClickUtils.Attach(yes, delegate { _confirmGo.SetActive(false); SendEnabled(true); });
            ClickUtils.Attach(no, delegate
            {
                _confirmGo.SetActive(false);
                FlipToggle(false);
                SetStatus("已取消，保持关闭。");
            });
            _confirmGo.SetActive(false);

            // 进度区
            _progressGo = UiKit.MakeRect("Progress", side).gameObject;
            Layout(UiRects.Of(_progressGo.transform), 10f, -118f, W - 20f, 44f);
            _progressText = UiKit.MakeText("PText", _progressGo.transform, "准备读取…", 11f, Sub, TextAnchor.UpperLeft);
            Layout(UiRects.SelfOf(_progressText), 6f, 0f, W - 32f, 18f);
            var barBg = UiKit.MakeImage("BarBg", _progressGo.transform,
                ChatUiBuilder.MakeSlicedSprite(TrackBg, 6, 2), TrackBg, Image.Type.Sliced);
            Layout(UiRects.SelfOf(barBg.GetComponent<Image>()), 6f, -22f, W - 32f, 10f);
            var fill = UiKit.MakeImage("BarFill", barBg.transform,
                ChatUiBuilder.MakeSlicedSprite(Green, 6, 2), Green, Image.Type.Simple);
            var frt = UiRects.SelfOf(fill.GetComponent<Image>());
            frt.anchorMin = Vector2.zero; frt.anchorMax = Vector2.one;
            frt.offsetMin = Vector2.zero; frt.offsetMax = Vector2.zero;
            var fimg = fill.GetComponent<Image>();
            fimg.type = Image.Type.Filled;
            fimg.fillMethod = Image.FillMethod.Horizontal;
            fimg.fillAmount = 0f;
            _progressFill = fimg;
            _progressGo.SetActive(false);

            // 列表容器（手动摆位，无滚动无遮罩）
            _listGo = UiKit.MakeRect("List", side).gameObject;
            Layout(UiRects.Of(_listGo.transform), 10f, -216f, W - 20f, 0f);
            UiRects.Of(_listGo.transform).anchorMin = new Vector2(0f, 0f);
            UiRects.Of(_listGo.transform).anchorMax = new Vector2(1f, 1f);
            UiRects.Of(_listGo.transform).offsetMin = new Vector2(10f, 8f);
            UiRects.Of(_listGo.transform).offsetMax = new Vector2(-10f, -118f);

            // 详情块（盖列表）
            _detailGo = UiKit.MakeImage("Detail", side,
                ChatUiBuilder.MakeSlicedSprite(CardBg, 12, 5), CardBg, Image.Type.Sliced).gameObject;
            UiRects.SelfOf(_detailGo.GetComponent<Image>()).anchorMin = new Vector2(0f, 0f);
            UiRects.SelfOf(_detailGo.GetComponent<Image>()).anchorMax = new Vector2(1f, 1f);
            UiRects.SelfOf(_detailGo.GetComponent<Image>()).offsetMin = new Vector2(10f, 8f);
            UiRects.SelfOf(_detailGo.GetComponent<Image>()).offsetMax = new Vector2(-10f, -118f);
            _detailText = UiKit.MakeText("DText", _detailGo.transform, "", 13f, Ink, TextAnchor.UpperLeft);
            // 上留 40（标题+返回行）、下留 46（三态按钮行）——正文再长也被截断兜底，
            // 12-11 实机：长描述溢出卡片把按钮全糊了。
            UiKit.Stretch(UiRects.SelfOf(_detailText), 12f, 44f, 104f, 46f);
            // 世界观闸②：认识等级三态（12-11 用户拍板，按人认识世界的方式）——
            // 共识=人尽皆知 / 传闻=被动耳闻（默认）/ 保密=AI 完全不知道。
            // "亲身经历"不在这里：NPC 在游戏里真遇到时走它自己的经历账本。
            // 底部行：标签 + 三态按钮（同一行，不再和返回钮叠位——返回钮挪到顶部右侧）
            var visLbl = UiKit.MakeText("VisTip", _detailGo.transform,
                "AI 认知：", 13f, Sub, TextAnchor.MiddleLeft);
            var vlRt = UiRects.SelfOf(visLbl);
            vlRt.anchorMin = new Vector2(0f, 0f); vlRt.anchorMax = new Vector2(0f, 0f);
            vlRt.pivot = new Vector2(0f, 0f);
            vlRt.sizeDelta = new Vector2(80f, 26f);
            vlRt.anchoredPosition = new Vector2(12f, 12f);
            _visBtns = new Button[3];
            string[] lvLabels = { "共识", "传闻", "保密" };
            for (int vi = 0; vi < 3; vi++)
            {
                int captured = vi;
                var vb = MakeButton("Vis_" + vi, _detailGo.transform, lvLabels[vi], Sub, 64f);
                var brt = UiRects.SelfOf(vb.GetComponent<Image>());
                brt.anchorMin = new Vector2(0f, 0f); brt.anchorMax = new Vector2(0f, 0f);
                brt.pivot = new Vector2(0f, 0f);
                brt.sizeDelta = new Vector2(64f, 30f);
                brt.anchoredPosition = new Vector2(96f + vi * 68f, 10f);
                ClickUtils.Attach(vb, delegate { SendVisibility(captured); });
                _visBtns[vi] = vb;
            }
            var back = MakeButton("Back", _detailGo.transform, "返回列表", TrackBg, Sub, 84f);
            var bkRt = UiRects.SelfOf(back.GetComponent<Image>());
            bkRt.anchorMin = new Vector2(1f, 1f); bkRt.anchorMax = new Vector2(1f, 1f);
            bkRt.pivot = new Vector2(1f, 1f);
            bkRt.sizeDelta = new Vector2(84f, 26f);
            bkRt.anchoredPosition = new Vector2(-10f, -8f);
            ClickUtils.Attach(back, delegate { _detailGo.SetActive(false); });
            _detailGo.SetActive(false);
        }

        private static void BuildOpenButton(RectTransform bg)
        {
            var title = bg.Find("Title");
            var src = title != null ? title.Find("CloseBtn") : null;
            if (src == null) return;
            var old = title.Find("ModIntelBtn");
            if (old != null) return;
            var go = UnityEngine.Object.Instantiate(src.gameObject) as GameObject;
            if (go == null) return;
            go.name = "ModIntelBtn";
            go.transform.SetParent(title, false);
            go.SetActive(true);
            var rt = go.GetComponent<RectTransform>();
            var srt = src.GetComponent<RectTransform>();
            rt.anchorMin = srt.anchorMin; rt.anchorMax = srt.anchorMax; rt.pivot = srt.pivot;
            rt.sizeDelta = srt.sizeDelta;
            // 落点：✕ 左边；若「须知」按钮（NoticeBtn）已在，再往它左边挪一个身位
            //（12-11 实机：只按 ✕ 算会和须知钮完全重叠，字叠字）。
            float x = srt.anchoredPosition.x - srt.sizeDelta.x - 6f;
            var notice = title.Find("NoticeBtn");
            if (notice != null)
            {
                var nrt = notice.GetComponent<RectTransform>();
                x = nrt.anchoredPosition.x - nrt.sizeDelta.x - 6f;
            }
            rt.anchoredPosition = new Vector2(x, srt.anchoredPosition.y);
            var txt = go.GetComponentInChildren<Text>();
            if (txt != null) { txt.text = "模组"; txt.fontSize = 13; txt.color = Green; }
            var btn = go.GetComponent<Button>();
            if (btn != null) ClickUtils.Attach(btn, delegate { ToggleOpen(); });
        }

        // ------------------------------------------------------------------ 行为

        private static void ToggleOpen()
        {
            if (_side == null) return;
            _open = !_open;
            _side.SetActive(_open);
            if (_open) RefreshFromConfig();
        }

        private static void ShowConfirm()
        {
            if (_confirmGo == null) return;
            _progressGo.SetActive(false);
            _confirmGo.SetActive(true);
            SetStatus("开启前请确认 token 开销。");
        }

        private static void RefreshFromConfig()
        {
            if (_ws == null) return;
            _ws.SendRequest("get_config", new JObject(), resp =>
            {
                if (resp?["ok"]?.Value<bool>() != true) return;
                var ui = resp["data"]?["ui"];
                bool on = ui?["read_other_mods"]?.Value<bool>() ?? false;
                FlipToggle(on);
                SetStatus(on ? "已开启：AI 知道这些外来造物。" : "关闭中：AI 不会知道其他模组的存在。");
                if (on)
                {
                    if (_mods.Count == 0) RequestList(delegate { if (_mods.Count == 0) StartScan(); });
                    else RenderList();
                }
                else RenderList();
            }, 8000);
        }

        private static void SendEnabled(bool on)
        {
            if (_ws == null) return;
            var p = new JObject { ["config"] = new JObject { ["ui"] = new JObject { ["read_other_mods"] = on } } };
            _ws.SendRequest("set_config", p, resp =>
            {
                bool ok = resp?["ok"]?.Value<bool>() == true;
                if (!ok)
                {
                    FlipToggle(!on);
                    SetStatus("保存失败：" + (resp?["error"]?.ToString() ?? "?"));
                    return;
                }
                if (on) { SetStatus("已开启，开始读取模组…"); StartScan(); }
                else { SetStatus("已关闭：不再注入对话（清单保留）。"); }
            }, 10000);
        }

        private static void StartScan()
        {
            if (_ws == null) return;
            _confirmGo.SetActive(false);
            _progressGo.SetActive(true);
            _listGo.SetActive(false);
            _detailGo.SetActive(false);
            if (_progressFill != null) _progressFill.fillAmount = 0.08f;
            if (_progressText != null) _progressText.text = "准备读取…";
            ModIntelScanner.Scan(_ws,
                delegate (int i, int n, string label)
                {
                    if (_progressText != null) _progressText.text = label;
                    if (_progressFill != null) _progressFill.fillAmount = Mathf.Clamp01((float)(i + 1) / (n + 1));
                },
                delegate (bool ok, int count, string err)
                {
                    if (_progressFill != null) _progressFill.fillAmount = ok ? 1f : 0.2f;
                    _progressGo.SetActive(false);
                    if (!ok) { SetStatus("读取失败：" + err); return; }
                    SetStatus("已读取 " + count + " 个模组，AI 已能感知。");
                    _page = 0;
                    RequestList(null);
                });
        }

        /// <summary>世界观闸②：把单个模组的认识等级写回 Python（回包后重拉列表刷点色）。</summary>
        private static void SendVisibility(int levelIdx)
        {
            if (_ws == null || _curDetail == null) return;
            string name = (string)_curDetail["name"];
            string level = levelIdx == 0 ? "public" : levelIdx == 1 ? "rumor" : "hidden";
            var p = new JObject { ["name"] = name, ["level"] = level };
            _ws.SendRequest("set_mod_visibility", p, resp =>
            {
                bool ok = resp?["ok"]?.Value<bool>() == true;
                SetStatus(ok ? "「" + name + "」已设为" + (level == "public" ? "共识" : level == "rumor" ? "传闻" : "保密") + "。"
                             : "设置失败：" + (resp?["error"]?.ToString() ?? "?"));
                RequestList(null);
            }, 8000);
        }

        private static void RequestList(Action onDone)
        {
            if (_ws == null) { onDone?.Invoke(); return; }
            _ws.SendRequest("list_mod_intel", new JObject(), resp =>
            {
                _mods.Clear();
                var arr = resp?["data"]?["mods"] as JArray;
                if (arr != null) foreach (var t in arr) if (t is JObject o) _mods.Add(o);
                RenderList();
                onDone?.Invoke();
            }, 8000);
        }

        private static void RenderList()
        {
            if (_listGo == null) return;
            var area = UiRects.Of(_listGo.transform);
            for (int i = area.childCount - 1; i >= 0; i--)
                UnityEngine.Object.Destroy(area.GetChild(i).gameObject);
            _listGo.SetActive(true);
            if (_mods.Count == 0)
            {
                var empty = UiKit.MakeText("Empty", area, "还没有读到任何模组。", 13f, Faint, TextAnchor.UpperCenter);
                Layout(UiRects.SelfOf(empty), 0f, -30f, W - 20f, 24f);
                return;
            }
            int pages = Mathf.Max(1, (_mods.Count + PageSize - 1) / PageSize);
            if (_page >= pages) _page = pages - 1;
            if (_page < 0) _page = 0;
            int from = _page * PageSize;
            int to = Mathf.Min(from + PageSize, _mods.Count);
            float y = -4f;
            for (int i = from; i < to; i++)
            {
                var m = _mods[i];
                string name = CleanTags((string)m["name"] ?? "?");
                string kind = (string)m["kind"] ?? "";
                var card = UiKit.MakeImage("Row_" + i, area,
                    ChatUiBuilder.MakeSlicedSprite(TrackBg, 8, 3), TrackBg, Image.Type.Sliced);
                Layout(UiRects.SelfOf(card.GetComponent<Image>()), 0f, y, W - 20f, 34f);
                y -= 38f;
                // ★ 单行截断 ★：MakeText 默认横向换行，长模组名（如"宝和通法·形天剑法…"）
                // 会撑出 30 高的卡片压到下一行（12-11 实机叠字）。超宽就裁字加省略号。
                string shownName = name.Length > 15 ? name.Substring(0, 15) + "…" : name;
                var nt = UiKit.MakeText("N", card, shownName, 14f, Ink, TextAnchor.MiddleLeft,
                                        wrap: false);
                var nrt = UiRects.SelfOf(nt);
                nrt.anchorMin = Vector2.zero; nrt.anchorMax = new Vector2(1f, 1f);
                nrt.offsetMin = new Vector2(12f, 0f); nrt.offsetMax = new Vector2(-58f, 0f);
                var badge = UiKit.MakeText("K", card, kind == "melon" ? "插件" : "游戏", 12f, Green, TextAnchor.MiddleRight, wrap: false);
                var brt = UiRects.SelfOf(badge);
                brt.anchorMin = new Vector2(1f, 0f); brt.anchorMax = new Vector2(1f, 1f);
                brt.pivot = new Vector2(1f, 0.5f);
                brt.sizeDelta = new Vector2(48f, 0f);
                brt.anchoredPosition = new Vector2(-10f, 0f);
                string dlv = (string)m["visibility"] ?? "rumor";
                if (dlv != "hidden")
                {
                    var dotColor = dlv == "public" ? Green : Faint;
                    var dot = UiKit.MakeImage("Dot", card,
                        ChatUiBuilder.MakeCircleSprite(dotColor, 24), dotColor, Image.Type.Simple);
                    dot.anchorMin = new Vector2(0f, 0.5f); dot.anchorMax = new Vector2(0f, 0.5f);
                    dot.pivot = new Vector2(0f, 0.5f);
                    dot.sizeDelta = new Vector2(8f, 8f);
                    dot.anchoredPosition = new Vector2(4f, 0f);
                    dot.GetComponent<Image>().raycastTarget = false;
                }
                var btn = card.gameObject.AddComponent<Button>();
                btn.targetGraphic = card.GetComponent<Image>();
                var captured = m;
                ClickUtils.Attach(btn, delegate { ShowDetail(captured); });
            }
            // 分页条
            var bar = UiKit.MakeRect("Pager", area);
            Layout(bar, 0f, y, W - 20f, 30f);
            var prev = MakeButton("Prev", bar, "‹ 上一页", _page > 0 ? Green : Faint, 84f);
            Layout(UiRects.SelfOf(prev.GetComponent<Image>()), 0f, 0f, 84f, 28f);
            _pageText = UiKit.MakeText("PT", bar, (_page + 1) + " / " + pages + "（共 " + _mods.Count + " 个）",
                                       12f, Sub, TextAnchor.MiddleCenter);
            Layout(UiRects.SelfOf(_pageText), 90f, 0f, W - 208f, 28f);
            var next = MakeButton("Next", bar, "下一页 ›", _page < pages - 1 ? Green : Faint, 84f);
            Layout(UiRects.SelfOf(next.GetComponent<Image>()), W - 108f, 0f, 84f, 28f);
            if (_page > 0) ClickUtils.Attach(prev, delegate { _page--; RenderList(); });
            if (_page < pages - 1) ClickUtils.Attach(next, delegate { _page++; RenderList(); });
        }

        private static void ShowDetail(JObject m)
        {
            if (_detailText == null) return;
            _curDetail = m;
            string lv = (string)m["visibility"] ?? "rumor";
            if (_visBtns != null)
            {
                for (int vi = 0; vi < 3; vi++)
                {
                    bool cur = (vi == 0 && lv == "public") || (vi == 1 && lv == "rumor") || (vi == 2 && lv == "hidden");
                    ContactUiBuilder.SetChipSelected(_visBtns[vi].gameObject, cur);
                }
            }
            var nm = (string)m["name"] ?? "?";
            var lines = new List<string> { CleanTags(nm), "" };
            string kind = (string)m["kind"] ?? "";
            if (!string.IsNullOrEmpty(kind)) lines.Add("类型：" + (kind == "melon" ? "MelonLoader 插件" : "游戏模组"));
            string author = (string)m["author"] ?? "";
            if (!string.IsNullOrEmpty(author)) lines.Add("作者：" + author);
            string ver = (string)m["version"] ?? "";
            if (!string.IsNullOrEmpty(ver)) lines.Add("版本：" + ver);
            string desc = CleanTags((string)m["desc"] ?? "");
            // 截断兜底：模组说明动辄几百字（炼妖壶实测 500+），溢出卡片就糊按钮
            if (desc.Length > 150) desc = desc.Substring(0, 150) + "……（完整说明见创意工坊页）";
            if (!string.IsNullOrEmpty(desc)) lines.Add(desc);
            lines.Add("");
            lines.Add(lv == "hidden" ? "（当前对 AI 保密：不会出现在它的认知里。）"
                      : lv == "public" ? "（AI 视之为世间常识：知道名字，也知道它是做什么的。）"
                      : "（AI 只是听过这个名字：不知道具体功能；"
                      + "用过、见过之后才会真正了解。不主动提，玩家先谈或亲眼遇到才聊。）");
            _detailText.text = string.Join("\n", lines.ToArray());
            _detailGo.SetActive(true);
        }

        /// <summary>剥掉 Unity 富文本标签（工坊描述自带 &lt;color&gt;/&lt;size&gt;，
        /// 12-11 实机原样显示成一堆尖括号乱码）。`UnitSnapshot.StripRichTags` 是私有的，
        /// 这里用同规则的正则独立实现，不动那边的可见性。</summary>
        private static string CleanTags(string text)
        {
            if (string.IsNullOrEmpty(text)) return text ?? "";
            try { return System.Text.RegularExpressions.Regex.Replace(text, "<[^>]*>", ""); }
            catch { return text; }
        }

        // ------------------------------------------------------------------ 小件

        private static void FlipToggle(bool on)
        {
            if (_toggle == null) return;
            _suppressToggle = true;
            _toggle.isOn = on;
            _suppressToggle = false;
        }

        private static void SetStatus(string s)
        {
            if (_statusText != null) _statusText.text = s;
        }

        /// <summary>实心小按钮（白精灵染底色）。★ 不许再用透明精灵染色 ★——
        /// `Image.color` 是乘法染色，透明底染什么都是透明（导入确认键"隐形"事故同款，
        /// 12-11 一天内第二次踩）。`on` 时绿底白字（选中态），否则白底灰字。</summary>
        private static Button MakeButton(string name, Transform parent, string label, Color color, float w)
        {
            return MakeButton(name, parent, label, new Color(1f, 1f, 1f, 0.92f), color, w);
        }

        private static Button MakeButton(string name, Transform parent, string label, Color bg, Color text, float w)
        {
            var rt = UiKit.MakeImage(name, parent,
                ChatUiBuilder.MakeSlicedSprite(Color.white, 8, 3), bg, Image.Type.Sliced);
            rt.sizeDelta = new Vector2(w, 28f);
            var btn = rt.gameObject.AddComponent<Button>();
            btn.targetGraphic = rt.GetComponent<Image>();
            var txt = UiKit.MakeText("Label", rt, label, 13f, text, TextAnchor.MiddleCenter);
            UiKit.Stretch(UiRects.SelfOf(txt), 2f, 0f, 2f, 0f);
            return btn;
        }

        private static void Layout(RectTransform rt, float x, float y, float w, float h)
        {
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0f, 1f);
            rt.anchoredPosition = new Vector2(x, y);
            rt.sizeDelta = new Vector2(w, h);
        }
    }
}
