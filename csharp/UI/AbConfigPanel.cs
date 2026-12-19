/// <summary>
/// AB 预制体版配置面板 —— 游戏原生 UI 管理器体系（迁移），镜像 AbChatPanel。
///
/// 迁移史：①ModMain.Init 早期 Instantiate 到自建宿主 _chatUiRoot + 独立 Canvas（3100 压对话）
/// + 常驻显隐；②随对话窗统一迁到 g.ui.OpenUI + UIBase 继承（层级由游戏自动排，后开盖先开）。
///
/// 三件套（AbChatPanel 同款）：RegisterTypeInIl2Cpp（运行期懒注册！）→
/// g.ui.OpenUI(new UIType.UITypeBase(PrefabKey,(UILayer)0)) → AddComponent（逻辑装配不变）。
///
/// 创建时机 = 进入存档世界首帧（ModMain 的 Frame 探测调 EnsureResident，初始隐藏）：
/// 配置面板的常驻职责（F11 时代留下的理由：宿主不存在则无人响应）——**注意 F11 热键早已删除**，
/// 现入口 = 对话窗标题栏 ⚙（`ConfigPanelOpener.Toggle`）+ `AbPanelProber` 的进世界探测。
/// 时机安全性：能取到游戏日历 = 存档
/// 世界已加载、登录 UI 早已完成——避开「MelonLoader 初始化早期注册 UIBase 派生类型毒化
/// il2cpp 类型系统 → 登录原生崩溃」窗口（AbChatPanel 迁移实证教训）。
///
/// 显隐语义保持换壳不换魂：宿主常驻，ConfigPresenter 只显隐 BG(Window)（Tooltip 随之）；
/// 关闭 = HidePanel，不销毁宿主。SetAsLastSibling 保留为常驻体间排序兜底（对话⚙开配置场景）。
///
/// IL2CPP 约定同 AbChatPanel：AB_UI 符号下编译；UIBase 派生类型绝不能在初始化早期注册，
/// 注册+OpenUI 全部推迟到运行期 Frame 回调（EnsureResident 内幂等执行）。
/// UITypeBase 是 UIType 的嵌套类型（互操作程序集无顶层 UITypeBase）。
/// </summary>
#if AB_UI
using System;
using UnityEngine;
using UnityEngine.UI;

using static AgentLoopBridge.UiKit;

namespace AgentLoopBridge
{
    /// <summary>继承游戏 UIBase 走 g.ui 体系（AbChatPanel 同款）——注册必须运行期懒执行，
    /// 早期注册会毒化 il2cpp 类型系统（见类头注释）。</summary>
    public class AbConfigPanel : UIBase
    {
        private static AbConfigPanel _resident;  // 配置常驻宿主（进世界懒创建；销毁后 fake-null 自动重建）
        private static AbConfigPanel _current;   // 当前打开的实例（单例语义）
        private ConfigPresenter _presenter;
        private ConfigPanelRefs _refs;
        private bool _assembled;                 // 防重复 AddComponent/重复接事件

        // IL2CPP 硬约束（官方 Example.cs 实证）：缺此构造 → 注册 NRE 并毒化类型系统，同 AbChatPanel
        public AbConfigPanel(IntPtr ptr) : base(ptr) { }

        public static AbConfigPanel Resident => _resident;

        /// <summary>
        /// 配置面板此刻是否**真的显示着**（HotkeyGate 判「该不该屏蔽游戏原生快捷键」用）。
        ///
        /// 判据 = `_current != null`（本面板开过且没关）AND `presenter.IsPanelOpen`
        /// （= `BG.activeInHierarchy`，即屏幕上真的看得见）。两者缺一不可：
        ///   · 只看 `_current`：它曾在点过 ✕ 之后陈旧为真（CloseViaManager 漏清），
        ///     已在 CloseViaManager 里补齐，但保留 presenter 这一问做双保险——
        ///     "宿主引用非空"从来不是"看得见"，这是本类唯一想表达的事；
        ///   · 只看 presenter：常驻宿主建好但一次都没开过时，presenter 存在而窗口是灰的，
        ///     `_current` 为空正好把这段空窗排除掉。
        /// 注意 `IsPanelOpen` 内部必须用 activeInHierarchy（见 ConfigPresenter 处注释）：
        /// 用 activeSelf 的话，管理器关面板只灰根节点、`BG.activeSelf` 仍为真 → 这里会恒判"开着"
        /// → **游戏快捷键被永久屏蔽**，比不屏蔽严重得多。
        /// </summary>
        public static bool IsShowing
        {
            get
            {
                var r = _current;
                if (r == null) return false;
                try { return r._presenter != null && r._presenter.IsPanelOpen; }
                catch { return false; }   // GC 僵尸/已 Destroy：判否（宁可漏屏蔽，不可永久屏蔽）
            }
        }

        /// <summary>诊断/收尾用：立刻销毁常驻宿主（先从 UIMgr 注销再 Destroy）。</summary>
        public static void DestroyResident()
        {
            try
            {
                if (!IsAlive) return;
                var r = _resident;
                _resident = null;
                if (_current == r) _current = null;
                try { g.ui.CloseUI(r, true); } catch { }
                try { if (r != null) UnityEngine.Object.Destroy(r.gameObject); } catch { }
                ModMain.P("[AbConfigPanel] 常驻宿主已销毁（UIMgr 已注销）");
            }
            catch (Exception e) { ModMain.P("[AbConfigPanel] DestroyResident: " + e.Message); }
        }

        /// <summary>
        /// 验活（真机教训，AbContactPanel 同款）：面板被 il2cpp GC 回收后 C# 引用变"僵尸"——
        /// 连 == null 判空都会抛 ObjectCollectedException（原生指针已失效），裸 fake-null 检查会让
        /// EnsureResident 兜底永远走不到。统一判定四态：未创建（null）/正常/已 Destroy（fake-null，
        /// 丢弃引用）/被 GC（异常，丢弃引用）；注入类型的 C# 字段（_assembled 等）读自托管包装器，
        /// 验活通过后访问不受影响。
        /// </summary>
        public static bool IsAlive => AbPanelLifecycle.Alive(ref _resident);

        /// <summary>AB 资源键（= UITypeBase 名；OpenUI 按名从 g.res 取预制体，ModAbRes 双 key 兜底）</summary>
        public const string PrefabKey = "UIConfigAi";

        /// <summary>
        /// 懒创建常驻宿主（进世界首帧 Frame 探测调；宿主被游戏销毁后 fake-null 走重建）：
        /// 注册类型（运行期）→ OpenUI 挂游戏 UI 层 → 布局归一化 → 装配逻辑层（初始隐藏）。
        /// 已就绪直接 true。
        /// </summary>
        public static bool EnsureResident()
        {
            try
            {
                if (DiagSwitches.NoPanels) return false;   // 诊断开关：禁用面板
                // 验活优先（教训）：GC 僵尸引用连 == null 都会抛——IsAlive 统一判定并丢弃僵尸
                if (IsAlive && _resident._assembled) return true;
                // ①复用优先（方案 A）：管理器 CloseUI 不一定销毁实例——查到就复用，绝不重复 OpenUI
                try
                {
                    var exist = g.ui.GetUI(new UIType.UITypeBase(PrefabKey, (UILayer)0));
                    if (exist != null)
                    {
                        var comp = exist.gameObject.GetComponent<AbConfigPanel>();
                        if (comp != null && comp._assembled)
                        {
                            _resident = comp;
                            ModMain.P("[AbConfigPanel] 复用管理器保活的既有实例");
                            return true;
                        }
                    }
                }
                catch { }
                // 铁律：世界未就绪（日历 / playerUnit / MapMain 三条之一没到）绝不调 g.ui.OpenUI。
                // 剧情窗不在这条铁律里（09-21 删，来历见 AbPanelProber 文件头）。
                string gateWhy = AbPanelProber.GateReason();
                if (gateWhy.Length > 0)
                {
                    ModMain.P("[AbConfigPanel] 当前不宜创建（" + gateWhy + "），本次跳过");
                    return false;
                }
                // 四项前置（类型注册 / 核心 UI 类型 / 在线连接 / 预制体注入）——顺序与理由见
                // `AbPanelPreflight` 文件头。本面板**不要求在线**（纯本地读写，断线时也该能改设置）
                // ⇒ requireWs:false。统一成 true 会让玩家断线时打不开设置面板。
                if (AbPanelPreflight.Check<AbConfigPanel>(PrefabKey, false) != AbPanelPreflight.Ok) return false;
                ModMain.P("[AbConfigPanel] g.ui.OpenUI(\"" + PrefabKey + "\") 创建宿主...");
                var ui = g.ui.OpenUI(new UIType.UITypeBase(PrefabKey, (UILayer)0));
                if (ui == null) { ModMain.P("[AbConfigPanel] OpenUI 返回 null"); return false; }
                var go = ui.gameObject;
                go.name = "UIConfigAi";
                // 事故结论（勿回退）：实例根上的 Canvas/GraphicRaycaster 是【游戏 UIMgr
                // 自己挂的】——销毁它会打乱 UI 层布局、连累同层的剧情窗。不要在此销毁实例组件。
                var panel = go.GetComponent<AbConfigPanel>() ?? go.AddComponent<AbConfigPanel>();
                // 层级完全交给游戏：UIMgr.CreateUI 自己给实例挂 Canvas 并按 UILayer 排序
                // （预制体自带 Canvas 已由 ModAbRes 注入前剥离），此处不再触碰 sortingOrder。
                if (!panel.AssembleResident())
                {
                    // 修（世界输入门控事故同款，与 AbChatPanel:206 一字不差）：理由见 AbContactPanel
                    // 同名分支——Object.Destroy 绕过关窗契约会让登记项泄漏，世界输入被永久门控。
                    try { g.ui.CloseUI(new UIType.UITypeBase(PrefabKey, (UILayer)0), false); }
                    catch (Exception e) { ModMain.P("[AbConfigPanel] 装配失败 CloseUI: " + e.Message); }
                    return false;
                }
                _resident = panel;
                UiKit.NormalizeLayout(go, "AbConfigPanel");
                // 事故定案（勿回退）：不动兄弟位次、不 SetActive(false)（按需创建=用户要看，
                // 隐藏必须走 CloseUI 契约——见 AbConfigPanel.CloseViaManager / AbContactPanel 注释）。
                ModMain.P("[AbConfigPanel] 常驻宿主经 OpenUI 创建完成（游戏 UI 层，按需创建=直接显示，不动兄弟位次）");
                return true;
            }
            catch (Exception e)
            {
                ModMain.P("[AbConfigPanel] EnsureResident 异常: " + e);
                return false;
            }
        }

        /// <summary>
        /// 方案 A 契约：关闭交给游戏管理器（动画/CloseUIEnd/登记摘除全归它）。绝不自己
        /// SetActive(false)/Destroy——登记项泄漏会让世界输入被永久门控（事故根因）。
        /// </summary>
        public static void CloseViaManager()
        {
            try { g.ui.CloseUI(new UIType.UITypeBase(PrefabKey, (UILayer)0), false); }
            catch (Exception e) { ModMain.P("[AbConfigPanel] CloseUI: " + e.Message); }
            _resident = null;
            // 修（两处都是复制 AbContactPanel.CloseViaManager 带过来的）
            // ① 这一行原来写的是 `ModMain.ContactPresenterInstance = null;` —— 那是**传音簿**的语句。
            //    后果：关一次配置面板就把传音簿的 presenter 静态引用清空（下次点「传」要多绕一次
            //    EnsureResident 才自愈；若此刻传音簿正开着，`AbContactPanel.IsShowing` 会把它
            //    误判成"关着" → 面板明明开着却不屏蔽游戏快捷键）。配置面板没有资格动别人的引用。
            // ② 漏了本面板自己的 `_current`。后果：`IsOpen` 在点过 ✕ 之后**恒为真** →
            //    ChatPresenter 的 Esc 链会先去"关"一个已经关掉的配置面板（要按两次 Esc 才关得掉
            //    对话窗）；`IsShowing` 也因此必须绕开 `_current` 去问 presenter（见上）。
            //    这里补齐，让 `_current` 与真实开关状态一致。
            _current = null;
        }



        /// <summary>一次性装配逻辑层（ConfigPanelRefs + ConfigPresenter），幂等；装完保持隐藏</summary>
        private bool AssembleResident()
        {
            try
            {
                if (_assembled) return true;
                _refs = CollectRefs(transform);
                var missing = MissingCritical(_refs);
                if (missing.Count > 0)
                {
                    ModMain.P("[AbConfigPanel] 预制件缺少关键节点: " + string.Join(", ", missing.ToArray()));
                    return false;
                }
                // 分组改版诊断：行节点全部下沉到 Scroll/Viewport/Content 之后，**任何一条
                // 路径写错都只会静默变成 null**（输入框空着、开关不动）。这一行把新增节点一次列全，
                // 与 ChatWindow 的"可选节点清单"同款手法：一看就知道是预制件没打好还是代码接错。
                ModMain.P("[AbConfigPanel] 新增节点清单：LlmScroll=" + (_refs.LlmScroll != null) +
                          " InitiativeEnabled=" + (_refs.InitiativeEnabledToggle != null) +
                          " CompactionEnabled=" + (_refs.CompactionEnabledToggle != null) +
                          " RetainRatio=" + (_refs.RetainRatioInput != null) +
                          " ThresholdRatio=" + (_refs.ThresholdRatioInput != null) +
                          " Portrait=" + (_refs.PortraitToggle != null) +
                          " LlmTimeouts=" + (_refs.LlmTimeoutInput != null && _refs.LlmTimeoutNsInput != null
                                             && _refs.LlmBudgetInput != null && _refs.LlmRetriesInput != null) +
                          " SaveLlmBtn=" + (_refs.SaveLlmButton != null));
                // 提示词页的可选节点单独点一行：这两个键（删除/重置）缺失时只是"没有该功能"，
                // 而"预制件没打好"与"代码接错路径"在实机上表现一样（按钮不出现、无异常），
                // 所以把存在性直接打进日志 —— 一看就知道该去查哪边。
                ModMain.P("[AbConfigPanel] 提示词页可选节点：DeletePromptBtn=" +
                          (_refs.DeletePromptButton != null) +
                          " ResetPromptBtn=" + (_refs.ResetPromptButton != null));
                _presenter = gameObject.GetComponent<ConfigPresenter>() ?? gameObject.AddComponent<ConfigPresenter>();
                _presenter.Init(_refs, ChatGlobals.WsClientInstance);
                if (_refs.Window != null) _refs.Window.gameObject.SetActive(false);  // 初始隐藏
                _assembled = true;
                return true;
            }
            catch (Exception e)
            {
                ModMain.P("[AbConfigPanel] AssembleResident: " + e);
                return false;
            }
        }

        /// <summary>装配成败判定线：三页容器缺一即拒绝（其余行级节点 Presenter 侧 null 容错）</summary>
        private static System.Collections.Generic.List<string> MissingCritical(ConfigPanelRefs r)
        {
            var missing = new System.Collections.Generic.List<string>();
            if (r.Window == null) missing.Add("BG");
            if (r.PageLlm == null) missing.Add("BG/PageLlm");
            if (r.PagePrompt == null) missing.Add("BG/PagePrompt");
            if (r.ConnectionPage == null || r.InteractionPage == null ||
                r.MemoryPage == null || r.AdvancedPage == null) missing.Add("BG/PageLlm/Scroll/Viewport/Content: sections");
            if (r.ConfigActions == null || r.SaveLlmButton == null || r.TestLlmButton == null) missing.Add("BG/ConfigActions");
            if (r.TabLlmButton == null || r.TabInteractionButton == null ||
                r.TabMemoryButton == null || r.TabAdvancedButton == null ||
                r.TabPromptButton == null) missing.Add("BG/Tabs: buttons");
            return missing;
        }

        /// <summary>AB 面板是否处于打开状态</summary>
        public static bool IsOpen => _current != null;

        /// <summary>
        /// F11 / ⚙ 统一开关：懒创建兜底（进世界探测已建，此处兜底重建场景）→ 常驻体显隐
        /// （Hide 即关，不销毁；重开 ShowPanel 刷新）。npcId空=全量，非空=仅该Npc（对话内⚙）。
        /// </summary>
        public static bool HandleToggle(string npcId = null, string unitId = null, bool allowNpcPanel = true)
        {
            string n = (npcId ?? "").Trim();
            try
            {
                if (!EnsureResident())
                {
                    ModMain.P("[AbConfigPanel] 常驻宿主不可用（OpenUI 失败），本次不打开");
                    return false;
                }
                var r = _resident;
                if (r == null || !r._assembled || r._presenter == null)
                {
                    ModMain.P("[AbConfigPanel] 常驻宿主未就绪");
                    return false;
                }
                // 打开与否**只问 presenter**：`IsPanelOpen` = `BG.activeInHierarchy`。
                // 不要退回 `BG.activeSelf` —— 管理器关闭面板时会连同根节点一起置灰，
                // 而 activeSelf 是"本地开关"，根灰了它照样是 true → 会把"已关"误判成"已开"
                // → 走到下面的关分支 → 配置面板**再也打不开**（一并修）。
                bool open = r._presenter.IsPanelOpen;
                if (_current != null && _current != r) _current = null;
                if (open)
                {
                    // 已开：带 Npc 切该 Npc 并刷新（对话内⚙），空 Npc 则关（F11）
                    if (n.Length > 0) { r._presenter.ShowPanel(n, unitId, allowNpcPanel); r.transform.SetAsLastSibling(); }
                    else { r._presenter.HidePanel(); _current = null; return true; }
                }
                else
                {
                    r._presenter.ShowPanel(n, unitId, allowNpcPanel);
                    // 提到兄弟最上层：否则被后 SetAsLastSibling 的对话窗压住（对话⚙开配置场景）
                    r.transform.SetAsLastSibling();
                }
                _current = r;
                return true;
            }
            catch (Exception e)
            {
                ModMain.P("[AbConfigPanel] toggle failed: " + e.Message);
                return false;
            }
        }

        /// <summary>直开入口（未知调用方兼容）：EnsureResident + ShowPanel，语义同 HandleToggle 的开分支</summary>
        public static bool TryOpen(string npcId = null)
        {
            return HandleToggle(npcId);
        }

        /// <summary>常驻 tick（由 AbHotkeys 每帧调用）：Python 重启状态机必须继续推进——
        /// 宿主根在关闭态是 OFF 的，ConfigPresenter.Update 不再运行，故在此承接。</summary>
        public static void Tick()
        {
            try
            {
                if (!IsAlive) return;
                var r = _resident;
                if (r == null || r._presenter == null) return;
                r._presenter.TickRestart();
            }
            catch { }
        }

        /// <summary>只关不切（Esc 等外部入口用）：隐藏常驻体并清 _current；未开则无操作。</summary>
        public static void ClosePanel()
        {
            try
            {
                var r = _current;
                if (r == null || r._presenter == null) return;
                r._presenter.HidePanel();
                _current = null;
            }
            catch (Exception e)
            {
                ModMain.P("[AbConfigPanel] close failed: " + e.Message);
                _current = null;
            }
        }

        /// <summary>预制体 → ConfigPanelRefs（只做引用组装；外观完全由预制体负责）。
        /// 分组路径与 UIConfigAi.prefab 中的绑定节点同名</summary>
        /// <summary>装配（命名 InitPanel，避免与组件常见 Init 语义混淆；现经 AssembleResident 统一，保留兼容）</summary>
        private void InitPanel(string npcId = null)
        {
            try
            {
                if (!AssembleResident()) return;
                if (_resident == null) _resident = this;
                _presenter.ShowPanel(npcId);
                _current = this;
            }
            catch (Exception e)
            {
                ModMain.P("[AbConfigPanel] Init: " + e);
            }
        }

        private static ConfigPanelRefs CollectRefs(Transform root)
        {
            var r = new ConfigPanelRefs();
            r.Root = root.gameObject;
            r.Window = FindRt(root, "BG");
            r.CloseButton = FindGo(root, "BG/Title/CloseBtn");
            r.NoticeButton = FindGo(root, "BG/Title/NoticeBtn");
            r.StatusLabel = FindComp<Text>(root, "BG/Status");
            r.StatusOkLabel = FindComp<Text>(root, "BG/StatusOk");
            r.StatusWarnLabel = FindComp<Text>(root, "BG/StatusWarn");

            r.TabLlmButton = FindGo(root, "BG/Tabs/TabLlmBtn");
            r.TabPromptButton = FindGo(root, "BG/Tabs/TabPromptBtn");
            r.TabInteractionButton = FindGo(root, "BG/Tabs/TabInteractionBtn");
            r.TabMemoryButton = FindGo(root, "BG/Tabs/TabMemoryBtn");
            r.TabAdvancedButton = FindGo(root, "BG/Tabs/TabAdvancedBtn");
            r.PageLlm = FindGo(root, "BG/PageLlm");
            r.PagePrompt = FindGo(root, "BG/PagePrompt");

            const string Content = "BG/PageLlm/Scroll/Viewport/Content/";
            const string Llm = Content + "Connection/";
            const string Interaction = Content + "Interaction/";
            const string Memory = Content + "Memory/";
            const string Advanced = Content + "Advanced/";
            r.LlmScroll = FindComp<ScrollRect>(root, "BG/PageLlm/Scroll");
            r.ConnectionPage = FindGo(root, Content + "Connection");
            r.InteractionPage = FindGo(root, Content + "Interaction");
            r.MemoryPage = FindGo(root, Content + "Memory");
            r.AdvancedPage = FindGo(root, Content + "Advanced");
            r.ConfigActions = FindGo(root, "BG/ConfigActions");

            r.BaseUrlInput = FindComp<InputField>(root, Llm + "BaseUrlRow/Input");
            r.ApiKeyInput = FindComp<InputField>(root, Llm + "ApiKeyRow/Input");
            r.ModelInput = FindComp<InputField>(root, Llm + "ModelRow/Input");
            r.HeadersInput = FindComp<InputField>(root, Llm + "HeadersRow/Input");
            r.ImageToggle = FindComp<Toggle>(root, Llm + "ImageRow/ToggleBg");
            r.ReasoningInput = FindComp<InputField>(root, Llm + "ReasoningRow/Input");
            r.ReasoningNote = FindComp<Text>(root, Llm + "ReasoningRow/ReasoningNote");

            r.InitiativeEnabledToggle = FindComp<Toggle>(root, Interaction + "InitiativeEnabledRow/ToggleBg");
            r.MinIntervalInput = FindComp<InputField>(root, Interaction + "MinIntervalRow/Input");
            r.DailyChanceInput = FindComp<InputField>(root, Interaction + "DailyChanceRow/Input");
            r.NpcCooldownDaysInput = FindComp<InputField>(root, Interaction + "NpcCooldownDaysRow/Input");
            r.NpcCooldownRealInput = FindComp<InputField>(root, Interaction + "NpcCooldownRealRow/Input");
            r.LowThreshInput = FindComp<InputField>(root, Interaction + "LowThreshRow/Input");
            r.LowHalveToggle = FindComp<Toggle>(root, Interaction + "LowHalveRow/ToggleBg");
            r.RoomSpeakersInput = FindComp<InputField>(root, Interaction + "RoomSpeakersRow/Input");
            r.PortraitToggle = FindComp<Toggle>(root, Interaction + "PortraitRow/ToggleBg");

            r.CompactionEnabledToggle = FindComp<Toggle>(root, Memory + "CompactionEnabledRow/ToggleBg");
            r.CtxWindowInput = FindComp<InputField>(root, Memory + "CtxWindowRow/Input");
            r.RetainRatioInput = FindComp<InputField>(root, Memory + "RetainRatioRow/Input");
            r.ThresholdRatioInput = FindComp<InputField>(root, Memory + "ThresholdRatioRow/Input");

            r.PortInput = FindComp<InputField>(root, Advanced + "PortRow/Input");
            r.TimeoutInput = FindComp<InputField>(root, Advanced + "TimeoutRow/Input");
            r.LlmTimeoutInput = FindComp<InputField>(root, Advanced + "LlmTimeoutRow/Input");
            r.LlmTimeoutNsInput = FindComp<InputField>(root, Advanced + "LlmTimeoutNsRow/Input");
            r.LlmBudgetInput = FindComp<InputField>(root, Advanced + "LlmBudgetRow/Input");
            r.LlmRetriesInput = FindComp<InputField>(root, Advanced + "LlmRetriesRow/Input");
            r.SaveLlmButton = FindGo(root, "BG/ConfigActions/SaveLlmBtn");
            r.TestLlmButton = FindGo(root, "BG/ConfigActions/TestLlmBtn");
            r.TooltipGo = FindGo(root, "Tooltip");
            r.TooltipText = FindComp<Text>(root, "Tooltip/TooltipText");

            r.FileScroll = FindComp<ScrollRect>(root, "BG/PagePrompt/FileScroll");
            r.FileListContent = FindRt(root, "BG/PagePrompt/FileScroll/Viewport/Content");
            r.FileItemTemplate = FindGo(root, "BG/FileItem");
            r.PromptInput = FindComp<InputField>(root, "BG/PagePrompt/PromptInput");
            r.PromptScroll = FindComp<ScrollRect>(root, "BG/PagePrompt/PromptInput");  // 预制件外挂滚动（超长内容滚轮），代码版构建 null 容错
            r.CurrentFileLabel = FindComp<Text>(root, "BG/PagePrompt/CurrentFileLabel");
            r.SavePromptButton = FindGo(root, "BG/PagePrompt/SavePromptBtn");
            r.NewNpcInput = FindComp<InputField>(root, "BG/PagePrompt/NewNpcInput");
            r.NewNpcButton = FindGo(root, "BG/PagePrompt/NewNpcBtn");
            r.DeletePromptButton = FindGo(root, "BG/PagePrompt/DeletePromptBtn");   // 可选节点，缺失=无删除功能
            // 重置为默认：**可选节点**，缺失=无重置功能（不阻塞面板装配）。
            // 正路 = `scripts/dev/prefab_patch_prompt_reset.py` 把节点补进预制件 → 重打 AB；
            // 路径名与 ConfigUiBuilder 的构建名、补丁脚本三者严格同名（改名三处一起改）。
            r.ResetPromptButton = FindGo(root, "BG/PagePrompt/ResetPromptBtn");
            return r;
        }


        private void OnDestroy()
        {
            if (_resident == this) _resident = null;
            if (_current == this) _current = null;
        }
    }
}
#endif // AB_UI
