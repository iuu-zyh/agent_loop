/// <summary>
/// 核心托管 UI 类型的 Il2Cpp 注册入口。
///
/// ★ 历史：本文件曾叫「三 UI 装配器」，含一个 `Compose()` 用来搭**代码版** UI 链
///   （ChatUiBuilder/ConfigUiBuilder/ContactUiBuilder 的 Build），供自测工程
///   SelfTestBoot 使用。自测工程与代码版 UI 链已全部移除（只保留 AB 预制体版），
///   `Compose` / `Composed` 一并删除 —— 它们全工程零调用方，属于死代码。
///
/// ★ 但 `EnsureCoreTypesRegistered()` 是**活的、被依赖的**，不是死代码：
///   它是 ChatWindow/ChatPresenter/ConfigPresenter/ContactPresenter/HoverTip 五个托管类型的
///   唯一注册入口，调用点 = `ModMain.Init` 第 5 段 + 三个 Ab*Panel 的 EnsureResident（OpenUI 前）。
///   09-17 实机事故正是"把 Compose 当死代码、连它的调用点一起删掉"造成的：
///   没人注册 ⇒ `GetComponent<ContactPresenter>()` 的泛型静态构造抛 TypeInitializationException
///   （CLR 缓存该失败 ⇒ 该 T 永久不可用）⇒ F10 传音簿/对话窗全灭，回滚又绕过 UIMgr
///   ⇒ 世界输入被门控（人物动不了、UI 打不开）。改动本文件前先读 §13.4 与那条注释。
///
///   ⚠ 删 `Compose` 时**没有**动这个方法的任何调用点，就是这个原因。
///
/// 硬约束：触 Unhollower 注册，仅主线程调用。
/// </summary>
using System;

namespace AgentLoopBridge
{
    public static class UiComposer
    {
        // ---- 核心托管 UI 类型的 Il2Cpp 注册 --------------------------------
        //
        // ★ 这不是"代码版装配链"的一部分，AB 构建同样离不开它 ★
        // AB 三面板装配时都对 presenter 做
        // `GetComponent<X>() ?? AddComponent<X>()`，而 X（ChatWindow/ChatPresenter/
        // ConfigPresenter/ContactPresenter/HoverTip）都是本程序集的**托管** MonoBehaviour。
        // 没注册进 Il2Cpp 时 Unhollower 造不出它的 Il2CppSystem.Type
        // （`ClassInjector.ClassFromTypePatch` 里 NRE）→
        // `GameObject+MethodInfoStoreGeneric_GetComponent_Public_T_0`1<T>` 的**静态构造**抛
        // `TypeInitializationException`，而 CLR 会**缓存**该失败 ⇒ 这个 T 的
        // GetComponent/AddComponent 在本次进程内**永久不可用**（不会再自愈）。
        //
        // 09-17 实机事故：`Compose` 的调用点被删（全工程零调用方，只当"死代码"看待）⇒
        // 全进程没人注册这五个类型 ⇒ 传音簿（点主 HUD 的「传」按钮，本 mod 已无热键）
        // `AssembleResident` 在 `GetComponent<ContactPresenter>()` 上抛异常，随后回滚又绕过 UIMgr
        // 直接 Destroy ⇒ 登记项泄漏 → **世界输入被门控（人物动不了、UI 打不开）**。
        // 详见 docs/archive/2026-09-17-群聊编排/设计定稿.md §13.4。
        //
        // 教训（迁移定案，仍然成立）：AbChatPanel/AbConfigPanel/AbContactPanel 三面板
        // **继承游戏 UIBase**，它们的注册【不能】发生在初始化早期（毒化类型系统 → 登录 UI
        // 原生崩溃），只能运行期懒注册（各面板 EnsureResident 内）。上面五个是纯
        // MonoBehaviour，从 UI-2 时代起就是初始化期注册，不受此限。
        private static readonly string[] _coreTypeNames =
        { "ChatWindow", "ChatPresenter", "ConfigPresenter", "ContactPresenter", "HoverTip" };
        private static readonly bool[] _coreTypeDone = new bool[5];

        /// <summary>
        /// 把五个宿主托管的 UI 类型注册进 Il2Cpp。**幂等、可重入、绝不抛**。
        ///
        /// 调用点（三处，缺一不可）：
        ///  ① `ModMain.Init` 第 5 段——沿用本方法原先的调用时序（初始化期注册纯 MonoBehaviour）；
        ///  ② `AbChatPanel.EnsureResident` / ③ `AbConfigPanel` / `AbContactPanel`——
        ///     **OpenUI 之前**兜底再调一次：注册失败时干脆不建宿主，免得留下要回滚的僵尸登记。
        ///
        /// 返回值 = 是否**全部**就绪。false ⇒ 调用方应放弃本轮 UI 创建（别去 OpenUI）。
        /// 单项失败只记日志不抛：一个类型炸了不该连累另外四个（也便于日志一眼看出是谁）。
        /// </summary>
        public static bool EnsureCoreTypesRegistered()
        {
            bool all = true;
            for (int i = 0; i < _coreTypeDone.Length; i++)
            {
                if (_coreTypeDone[i]) continue;   // 重复 RegisterTypeInIl2Cpp 会抛，故记账
                try
                {
                    switch (i)
                    {
                        case 0: UnhollowerRuntimeLib.ClassInjector.RegisterTypeInIl2Cpp<ChatWindow>(); break;
                        case 1: UnhollowerRuntimeLib.ClassInjector.RegisterTypeInIl2Cpp<ChatPresenter>(); break;
                        case 2: UnhollowerRuntimeLib.ClassInjector.RegisterTypeInIl2Cpp<ConfigPresenter>(); break;
                        case 3: UnhollowerRuntimeLib.ClassInjector.RegisterTypeInIl2Cpp<ContactPresenter>(); break;
                        default: UnhollowerRuntimeLib.ClassInjector.RegisterTypeInIl2Cpp<HoverTip>(); break;
                    }
                    _coreTypeDone[i] = true;
                }
                catch (Exception e)
                {
                    all = false;   // 不置 _coreTypeDone：下次调用还会重试
                    ModMain.P("[AgentLoopBridge] ★核心 UI 类型注册失败 " + _coreTypeNames[i]
                              + "（该类型在本次进程内不可用）: " + e.Message);
                }
            }
            return all;
        }
    }
}
