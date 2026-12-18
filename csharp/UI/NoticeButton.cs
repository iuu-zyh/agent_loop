/// <summary>
/// 两枚「须知」入口按钮（10-23；12-15 对话窗那枚迁入预制件）。
///
/// ## 对话窗顶栏的那枚（`BG/NoticeBtn`）
/// 12-15 起在 `UIChatAi.prefab` 里（`scripts/dev/prefab_patch_chat_components.py` 补入，
/// 889 段，克隆自 CompactBtn）。本类只做**绑定**：找到预制件节点、挂点击（→ 须知面板「指南」页），
/// 并在群聊/单聊切换时显隐它。不再运行期克隆。
///
/// ## 对话窗上的位置（坐标实测自预制件，见 `docs/reference/csharp-iron-laws.md` §E）
/// <code>
///   ✕ CloseBtn(-0, 宽40)  ⚙ ConfigBtn(-39.8, 宽60)  ✎ DeleteBtn(-105.8, 宽64)
///   压缩 CompactBtn(-177.8, 宽64)  拉人 InviteBtn(-249.8)  踢人 KickBtn(-321.8)
/// </code>
/// 「须知」要**避开 ⚙ 与 ✎ 之间那 6px 缝隙**（-39.8 到 -105.8 之间只有 6px），
/// 因此放在**压缩键左边**（`-249.8`）—— 那一格原本是「工具」钮的位置（`ToolPanel.ToolBtnX`），
/// 而工具只在单聊显示、拉人/踢人只在群聊显示，两者永不同屏。于是：
///   · 单聊：… 压缩(-177.8) ｜ 工具(-249.8) ｜ **须知(-321.8)** ｜ 踢人(群聊时 -321.8，永不同屏)
///   · 群聊：… 拉人(-249.8) 踢人(-321.8) —— 须知与它们在群聊同屏会撞，
///     故 `SetRoomButtonsVisible(true)` 时把须知钮一并隐藏（见 `ChatWindow` 的调用点）。
/// </summary>
using System;
using UnityEngine;
using UnityEngine.UI;

namespace AgentLoopBridge
{
    internal static class NoticeButton
    {
        /// <summary>对话窗顶栏「须知」钮的名字（预制件节点名 + 群聊显隐找它用）。</summary>
        internal const string ChatButtonName = "NoticeBtn";

        /// <summary>对话窗顶栏须知钮的右缘坐标（= 工具钮左边 8px；预制件 `BG/NoticeBtn` 同值）。</summary>
        private const float ChatBtnX = -321.8f;
        private const float ChatBtnW = 64f;

        private static GameObject _chatBtn;

        /// <summary>
        /// 绑定对话窗顶栏的「须知」钮（预制件 `BG/NoticeBtn`）。重复调用幂等。
        /// 失败只记一行日志，绝不影响开窗。
        /// </summary>
        internal static GameObject EnsureChatButton(RectTransform bg)
        {
            try
            {
                if (bg == null) return null;
                if (Alive(_chatBtn) && _chatBtn.transform.parent == bg) return _chatBtn;
                var found = bg.Find(ChatButtonName);
                if (found == null)
                {
                    _chatBtn = null;
                    ModMain.P("[Notice] 预制件缺 BG/" + ChatButtonName + " → 对话窗「须知」入口不可用");
                    return null;
                }
                _chatBtn = found.gameObject;
                if (_chatBtn.activeSelf) _chatBtn.SetActive(false);   // 预制件出厂隐藏，由显隐逻辑点亮
                var btn = _chatBtn.GetComponent<Button>();
                if (btn != null) ClickUtils.Attach(btn, () => NoticePanel.Show(NoticeCore.TabGuide));
                ModMain.P("[Notice] 对话窗顶栏「须知」钮已绑定（x=" + ChatBtnX + "，= 工具钮左侧 8px）");
                return _chatBtn;
            }
            catch (Exception e)
            {
                ModMain.P("[Notice] 对话窗须知钮绑定失败（不影响其余功能）: " + e.Message);
                return null;
            }
        }

        /// <summary>对话窗切群聊时把须知钮一起收起（群聊那两格是拉人/踢人，会让位撞车）。</summary>
        internal static void SetChatButtonVisible(bool show)
        {
            try { if (Alive(_chatBtn)) _chatBtn.SetActive(show); } catch { }
        }

        private static bool Alive(GameObject go)
        {
            if (go == null) return false;
            try { return go != null; } catch { return false; }   // GC 僵尸：判空即抛
        }
    }
}
