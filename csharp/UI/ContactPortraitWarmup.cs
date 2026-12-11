/// <summary>
/// 通讯录立绘**逐个预热**（12-11）—— 开面板时把缓存里缺脸的人走一次游戏原生立绘 API，
/// 渲进本面板自己的离屏槽位，落盘进 `PortraitCache`，此后行上直接贴脸。
///
/// ## 为什么需要
/// `PortraitCache` 的 PNG 只在**单聊开窗**（`AbChatPanel.FillPortraits` → `RequestCapture`）
/// 和**群聊预热**（`RoomPortraitWarmup`）时产生。通讯录是第三张要脸的 UI，但它覆盖
/// 「全部关系」——从没聊过的人永远排不进前两个来源，症状就是实机截图里
/// 「点进对话窗有头像，通讯录里却是占位圆」。
///
/// ## 为什么用**自己的离屏槽位**而不借对话窗的
/// `RoomPortraitWarmup` 必须复用单聊槽位（宿主是对话窗）。本类宿主是通讯录面板，
/// 借槽位就要和单聊/群聊预热互斥撤队（它们 Stop 的理由——错脸静默固化——在这里同样成立，
/// 但我们没有"谁先谁后"的可靠信号）。自建一个 120×120、挪出屏幕、不吃射线的 RawImage，
/// 三路捕获各用各的槽位，天然不串。并发渲染安全性与游戏自己开两个立绘槽（聊天窗+大立绘）
/// 同形。
///
/// ## 串行化（硬要求，同 `RoomPortraitWarmup`）
/// 同一时刻只让一个人在飞：渲 → 等捕获落盘/超时 → 下一个。不串行则 A 的捕获任务
/// 到期读到 B 的渲染结果，**把 B 的脸存成 A 的名字**——错脸静默固化在盘上。
///
/// ## 预算与失败面
/// · 每次开窗最多 8 人（面板可见行优先，`ContactPresenter` 入队时截断）；
/// · `PortraitService.Fill` 对 modelData 未就绪的单位返回 false → 跳过（不崩，计数进日志）；
/// · `DiagSwitches.NoPortraits` / `PortraitService.Enabled=false` 时整功能静默关闭。
/// </summary>
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace AgentLoopBridge
{
    internal static class ContactPortraitWarmup
    {
        private const float PerShotSeconds = 1.5f;   // 单人"渲染→落盘"上限（同群聊预热）

        private class Shot { public string Name; public string Id; public WorldUnitBase Unit; }

        private static readonly List<Shot> _queue = new List<Shot>();
        private static Shot _cur;
        private static bool _waiting;
        private static float _deadline;
        private static RawImage _scratch;
        private static int _skipped, _failed;

        /// <summary>是否正在预热（面板重开时不撤在飞的队）。</summary>
        public static bool Active { get { return _cur != null || _queue.Count > 0; } }

        /// <summary>为本面板建离屏槽位（一次性；随面板销毁自然回收）。</summary>
        public static RawImage EnsureSlot(RectTransform bg)
        {
            if (_scratch != null) return _scratch;
            var rt = UiKit.MakeRect("AvatarWarmSlot", bg);
            rt.anchorMin = rt.anchorMax = rt.pivot = new Vector2(0.5f, 0.5f);
            rt.sizeDelta = new Vector2(120f, 120f);
            // 挪出可视区（面板 380/500 宽，x=2000 在任何缩放下都在屏幕外）
            rt.anchoredPosition = new Vector2(2000f, 0f);
            var img = rt.gameObject.AddComponent<RawImage>();
            img.raycastTarget = false;
            img.color = new Color(1f, 1f, 1f, 0f);   // 就算哪天被挪回屏内也不会有鬼影
            _scratch = img;
            return _scratch;
        }

        /// <summary>排队一批（重复开窗时若上一队还在飞则**不重开**——撤队在飞的
        /// 代价是"这一轮谁都没补上脸"；调用方先判 `Active`）。
        /// 已有内存/盘上快照的直接跳过。</summary>
        public static void Start(List<System.Collections.Generic.KeyValuePair<string, WorldUnitBase>> missing)
        {
            Stop(true);
            if (missing == null) return;
            for (int i = 0; i < missing.Count; i++)
            {
                var kv = missing[i];
                var unit = kv.Value;
                if (unit == null) continue;
                string id = PortraitCache.IdOf(unit);
                if (string.IsNullOrEmpty(id)) continue;
                if (PortraitCache.TryGetSprite(id, out _)) continue;
                if (PortraitCache.HasOnDisk(id)) continue;
                _queue.Add(new Shot { Name = kv.Key, Id = id, Unit = unit });
            }
            if (_queue.Count > 0)
            {
                try { ModMain.P("[AvatarWarm] 通讯录预热排队 " + _queue.Count
                          + " 人（离屏槽位串行，每人一次立绘 API）"); } catch { }
            }
        }

        public static void Stop(bool silent = false)
        {
            if (_cur != null && _waiting) PortraitCache.CancelCapture(_cur.Id);
            if (!silent && _skipped + _failed > 0)
                ModMain.P("[AvatarWarm] 结束：跳过（无脸/失败）" + _failed
                          + " 人，撤队 " + (_queue.Count) + " 人");
            _queue.Clear();
            _cur = null;
            _waiting = false;
            _deadline = 0f;
            _skipped = 0;
            _failed = 0;
        }

        /// <summary>每帧推进（`ContactPresenter.Update` 调）。一帧最多一步。</summary>
        public static void Pump()
        {
            if (_scratch == null) return;
            if (DiagSwitches.NoPortraits || !PortraitService.Enabled) return;

            if (_cur == null)
            {
                if (_queue.Count == 0) return;
                _cur = _queue[0];
                _queue.RemoveAt(0);
                _waiting = false;
            }

            if (_waiting)
            {
                if (!PortraitCache.HasPendingCapture(_cur.Id))
                {
                    _cur = null;      // 落盘完成（或那侧自己放弃了）→ 换下一个
                    _waiting = false;
                    return;
                }
                if (Time.unscaledTime > _deadline)
                {
                    PortraitCache.CancelCapture(_cur.Id);
                    _failed++;
                    _cur = null;
                    _waiting = false;
                }
                return;
            }

            // 单位可能已离场/失效：Fill 内部有 try/catch，这里只判空引用形态
            if (_cur.Unit == null)
            {
                _skipped++;
                _cur = null;
                return;
            }
            bool ok = false;
            try { ok = PortraitService.Fill(_cur.Unit, _scratch); }
            catch { ok = false; }
            if (!ok)
            {
                _failed++;
                _cur = null;
                return;
            }
            PortraitCache.RequestCapture(_cur.Id, _scratch);
            _waiting = true;
            _deadline = Time.unscaledTime + PerShotSeconds;
        }
    }
}
