/// <summary>
/// 对话 UI 构建产物引用包 —— 纯数据类（非 MonoBehaviour）。
///
/// 职责只有一项：把 `UIChatAi.prefab`（`AbChatPanel.CollectRefs`）里预制好的 UGUI 节点握在手里，
/// 让 ChatWindow / ChatPresenter 通过字段访问，而不是到处 Find/GetComponent。
/// 没有任何方法，也不持有逻辑。
/// </summary>
using UnityEngine;
using UnityEngine.UI;

namespace AgentLoopBridge
{
    public class ChatWindowRefs
    {
        // ---- 整棵树 ----
        /// <summary>Canvas 根（含 CanvasScaler / GraphicRaycaster，sortingOrder=3000 压过普通 UI）</summary>
        public GameObject Root;

        // ---- 主面板 ----
        /// <summary>窗口面板。两种构建模式下含义不同、但**用法一致**：
        ///   · 代码版构建器（`ChatUiBuilder`）：右中锚点 520×760 的半透明深底；
        ///   · AB 预制体版（`AbChatPanel.CollectRefs`）：预制体里那个 `BG`（1200×800）。
        /// 它是一切"以窗口为坐标系"的覆盖层的父级与基准 —— 右侧「可做的事」侧边栏
        /// 与顶栏「工具」钮都挂在它下面（10-19）。
        ///
        /// **可选**：缺失时侧边栏不搭、开关只记一行日志，其余功能一字不变。
        /// ⚠️ 10-19 之前 `AbChatPanel.CollectRefs` **从不填这个字段**（恒 null）——
        ///   本次补上 `FindRt(root, "BG")`。谁把它再删掉，侧边栏就会静默消失
        ///   （`ToolPanel.Bind` 只打一行"BG 为空"就返回）。</summary>
        public RectTransform Window;
        /// <summary>当前 NPC 名（BG/NpcInput 顶部，Enter 自动填充，只读展示当前对话对象；不再支持手改切换）。</summary>
        public InputField NpcLabel;
        /// <summary>玩家名显示框（契约 BG/Playerput，左上角，只读展示不做切换入口）。
        /// 可选节点：缺失时按 null 容错</summary>
        public InputField PlayerLabel;
        /// <summary>关闭按钮（Button + ClickUtils，onClick 三步写法）</summary>
        public GameObject CloseButton;
        /// <summary>配置面板按钮（⚙，CloseBtn 左侧；点击 → ConfigPanelOpener）。
        /// AB 预制体未加该节点时为 null，按缺失容错</summary>
        public GameObject ConfigButton;
        /// <summary>消息滚动区</summary>
        public ScrollRect Scroll;
        /// <summary>消息区可见视口（RectMask2D 裁剪）</summary>
        public RectTransform Viewport;
        /// <summary>消息内容容器（VerticalLayoutGroup 纵向排布 + ContentSizeFitter 自适应高度）</summary>
        public RectTransform Content;
        /// <summary>底部消息输入框</summary>
        public InputField ChatInput;
        /// <summary>发送按钮（Button + ClickUtils，onClick 三步写法）</summary>
        public GameObject SendButton;
        /// <summary>群聊「跳过」按钮（契约 BG/Input/SkipBtn，**发送键正上方 8px**、同锚点同尺寸；
        /// 点击 = 这一轮玩家不置一词，让 NPC 按轮转顺序自己接下去）。
        ///
        /// **可选节点**（缺失 = 没有这个入口，其余功能一字不变）：出厂 `m_IsActive=0`，
        /// 由 `ChatWindow.SetRoomButtonsVisible` 在每次开窗时显式点亮/收起 —— 单聊的一轮就是
        /// "玩家问一句、NPC 答一句"，没有"让 NPC 自己接下去"这回事，所以它只在群聊模式可见。
        /// 预制件没打这个补丁时这里恒为 null，事件永不触发。</summary>
        public GameObject SkipButton;
        /// <summary>忙态标记（“NPC 回应中…”），回合中显示</summary>
        public GameObject BusyLabel;
        /// <summary>底部 token 统计条文本（契约 BG/StatsBar/Text，Text 直接挂 StatsBar 根亦可；可选节点，缺失容错=不显示统计）</summary>
        public Text StatsBarText;

        // ---- 删除模式（微信式多选，；全部可选节点，缺失容错=无删除功能）----
        /// <summary>标题栏删除按钮（契约 BG/DeleteBtn，旧位置 BG/Title/DeleteBtn 回退；点击 → Presenter 决定进入流程）</summary>
        public GameObject DeleteButton;
        /// <summary>标题栏压缩按钮（契约 BG/CompactBtn，删除键左侧；点击 → Presenter 走手动压缩流程。
        /// 新增；可选节点，缺失=无按钮，与 /compact 命令同通路）</summary>
        public GameObject CompactButton;
        /// <summary>删除模式底部操作条（契约 BG/DeleteBar，进入选择模式时显示、平时隐藏）</summary>
        public GameObject DeleteBar;
        /// <summary>全选/取消全选按钮（契约 BG/DeleteBar/SelectAllBtn）</summary>
        public GameObject SelectAllBtn;
        /// <summary>删除确认按钮（契约 BG/DeleteBar/DeleteConfirmBtn；两段确认：删除 → 确认删除）</summary>
        public GameObject DeleteConfirmBtn;
        /// <summary>取消按钮（契约 BG/DeleteBar/CancelBtn，退出选择模式）</summary>
        public GameObject CancelBtn;
        /// <summary>已选计数文本（契约 BG/DeleteBar/CountLabel）</summary>
        public Text CountLabel;

        // ---- 群聊动作按钮（P3 第 4 步「拉人 / 踢人」；全部可选节点，缺失容错=两个入口都没有）----
        /// <summary>拉人按钮（契约 BG/InviteBtn，压缩键左侧 8px；**仅群聊模式显示**，
        /// 由 `ChatWindow.SetRoomButtonsVisible` 在每次开窗时显式设置）。
        /// 出厂 `m_IsActive=0` ⇒ 预制件即使没打这个补丁、或 C# 显隐逻辑一次都没跑，
        /// 单聊窗看起来也和今天一样（宁可少两个按钮，也不要多两个点了没反应的）。</summary>
        public GameObject InviteButton;
        /// <summary>踢人按钮（契约 BG/KickBtn，再往左 8px；显隐同 InviteButton）</summary>
        public GameObject KickButton;

        // ---- 行模板（微信式：头像 + 气泡组成一行；代码版旧气泡模板供 ChatUiBuilder 用）----
        /// <summary>玩家行模板（契约 BG/Templates/UserRow：UserBubble + Useravatar）</summary>
        public GameObject UserRowTemplate;
        /// <summary>NPC 行模板（契约 BG/Templates/NpcRow：Npcavatar + NpcBubble）</summary>
        public GameObject NpcRowTemplate;
        /// <summary>玩家头像 RawImage（UserRowTemplate/Useravatar；立绘预填于此，克隆行共享纹理）</summary>
        public RawImage UserAvatarImg;
        /// <summary>NPC 头像 RawImage（NpcRowTemplate/Npcavatar；立绘预填于此，克隆行共享纹理）</summary>
        public RawImage NpcAvatarImg;

        // ---- 旧顶部大立绘槽位（已废：微信式头像接管立绘）。仅代码版 ChatUiBuilder 仍引用，保持字段以利编译）----
        /// <summary>旧左立绘占位（已废弃，恒 null）；保留以兼容未启用 AB_UI 的代码分支</summary>
        public RawImage PortraitLeft;
        /// <summary>旧右立绘占位（已废弃，恒 null）；保留以兼容未启用 AB_UI 的代码分支</summary>
        public RawImage PortraitRight;

        // ---- 对话窗组件（12-15 从运行期现搭迁入 UIChatAi.prefab；节点缺失时全部按可选容错）----
        /// <summary>顶栏「工具」钮（契约 BG/ToolBtn，出厂隐藏；只在单聊可见）。</summary>
        public GameObject ToolButton;
        /// <summary>顶栏「须知」钮（契约 BG/NoticeBtn，出厂隐藏；群聊时与踢人互斥）。</summary>
        public GameObject NoticeButton;
        /// <summary>右侧「可做的事」面板根（契约 BG/ToolSidePanel，出厂隐藏；外观/布局全在预制件）。</summary>
        public GameObject ToolPanel;
        /// <summary>工具面板头部关闭钮（契约 BG/ToolSidePanel/Head/Close）</summary>
        public Button ToolPanelClose;
        /// <summary>工具面板滚动区（契约 BG/ToolSidePanel/Scroll）</summary>
        public ScrollRect ToolPanelScroll;
        /// <summary>工具面板行容器（契约 BG/ToolSidePanel/Scroll/Viewport/Content）</summary>
        public RectTransform ToolPanelContent;
        /// <summary>工具面板行模板（契约 BG/ToolSidePanel/Templates/Row，出厂隐藏）</summary>
        public GameObject ToolRowTemplate;
        /// <summary>工具面板分组标题模板（契约 BG/ToolSidePanel/Templates/Group，出厂隐藏）</summary>
        public GameObject ToolGroupTemplate;

        /// <summary>左侧「修改压缩纪要」面板根（契约 BG/CompactEditPanel，出厂隐藏）</summary>
        public GameObject CompactEditPanel;
        /// <summary>纪要文本域容器（契约 BG/CompactEditPanel/Field，预制件自带 RectMask2D）</summary>
        public RectTransform CompactEditField;
        /// <summary>纪要多行输入框（契约 BG/CompactEditPanel/Field/EditInput，MultiLineNewline / 20000 字）</summary>
        public InputField CompactEditInput;
        /// <summary>纪要面板状态行（契约 BG/CompactEditPanel/Status）</summary>
        public Text CompactEditStatus;
        /// <summary>纪要面板发送钮（契约 BG/CompactEditPanel/Send）</summary>
        public Button CompactEditSend;
        /// <summary>纪要面板发送钮文案（契约 BG/CompactEditPanel/Send/Label）</summary>
        public Text CompactEditSendLabel;
        /// <summary>纪要面板关闭钮（契约 BG/CompactEditPanel/Head/Close）</summary>
        public Button CompactEditClose;

        /// <summary>「↓ N条新消息」浮动钮（契约 BG/Scroll/NewMsgBtn，出厂隐藏）</summary>
        public GameObject NewMsgButton;
        /// <summary>新消息浮动钮文案（契约 BG/Scroll/NewMsgBtn/Label）</summary>
        public Text NewMsgButtonLabel;

        /// <summary>@ 候选浮层根（契约 BG/Input/MentionPick，出厂隐藏）</summary>
        public GameObject MentionPick;
        /// <summary>@ 候选行模板（契约 BG/Input/MentionPick/Row，出厂隐藏）</summary>
        public GameObject MentionRowTemplate;

        /// <summary>图片附件预览条根（契约 BG/Input/AttachPreview，出厂隐藏；自带 ignoreLayout）</summary>
        public GameObject AttachPreview;
        /// <summary>附件缩略图模板（契约 BG/Input/AttachPreview/Thumb，出厂隐藏）</summary>
        public GameObject AttachThumbTemplate;

        /// <summary>内心思量折叠行模板（契约 BG/Templates/ThinkGroup，出厂隐藏）</summary>
        public GameObject ThinkGroupTemplate;
        /// <summary>压缩纪要折叠行模板（契约 BG/Templates/SummaryGroup，出厂隐藏）</summary>
        public GameObject SummaryGroupTemplate;

        // ---- 行模板（构建后 SetActive(false)，运行时克隆实例化）----
        /// <summary>玩家气泡（深蓝右对齐）</summary>
        public GameObject UserTemplate;
        /// <summary>NPC 气泡（浅色左对齐）</summary>
        public GameObject NpcTemplate;
        /// <summary>回合过程折叠组（头部按钮 + 内容容器）</summary>
        public GameObject StepGroupTemplate;
        /// <summary>系统提示行（居中灰字）</summary>
        public GameObject SystemTemplate;
        /// <summary>分隔条（“—— 主动传音 ——”式）</summary>
        public GameObject DividerTemplate;
    }
}