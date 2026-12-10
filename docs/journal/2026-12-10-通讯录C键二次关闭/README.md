# 通讯录 C 键二次按下 = 收起

## 需求

用户（12-10）：「按 C 打开聊天目录，再按 C 不能取消，只能 ESC，修复它」。
即把 09-24 定的「只开不关」快捷键改成**开/关同键**。

## 方案

分层照旧：判定在核（`HotkeyCore.Decide`），接线在 `AbHotkeys.TickContactHotkey`，
关闭入口新拆一个 `ContactPanelOpener.RequestClose`（与 `RequestOpen` 各自单一语义，
不复用 `Toggle`——「传」按钮的开关语义与挂起兑现路径保持一字不动）。

规则（新）：

| 现场 | 行为 |
|---|---|
| 没任何面板 | 打开传音簿（含挂起重试，原样） |
| **传音簿是最上层** | **关闭**（走 `ContactPresenter.Hide()`，与 ✕/ESC 同一条收口） |
| 对话窗/配置/须知在最上层 | 不响应（旧行为；那些面板有自己的 ✕/ESC） |
| 输入框聚焦（含传音簿搜索框） | 不响应——C 是打字 |
| 战斗中 / isEnableMap=False | 不响应（打开/关闭同闸） |

两条关键防复发：

1. `RequestClose` 先 `ClearPending()`：挂起的打开意图还在时按 C 关闭，若不清，
   09-20 的待开重试会在闸门一开时把面板**又弹回来**（"关掉后自己复活"）。
2. 关闭路径仍过 输入框/战斗/游戏闸 三道拦阻——`HotkeyCoreTests` 逐条钉住。

## 改动清单

- `csharp/UI/HotkeyCore.cs`：`Decision` 增 `Close`；`Decide` 增 `contactsTopmost` 入参；
  拦截顺序不变（其它面板顶层 → 输入框 → 战斗 → 游戏闸）。
- `csharp/UI/AbHotkeys.cs`：接 `HotkeyGate.ContactsTopmost()`，按 `d.Close` 分流；
  命中日志带（打开）/（关闭）方向。
- `csharp/UI/ContactPanelOpener.cs`：新增 `RequestClose()`。
- `csharp/UI/HotkeyGate.cs`：新增 `ContactsTopmost()`（同源 `OwnUiProbe`）。
- `csharp/UI/OwnUiProbe.cs`：面板名常量化 `PanelContacts`（字面量只写一处）。
- `csharp/UI/NoticeContentCore.cs`：须知文案「再按一次 C 收起」。
- 测试：`csharp/tests/HotkeyCoreTests` 新增 ⑨ 组开/关分流断言；
  `tests/test_contact_hotkey_contract.py` 更新锚点 + 关闭路径契约。

## 验证到哪

见本 journal 底部「运行记录」（构建 / C# 单测 / Python 契约 / 变异验证 / 部署 md5）。

## 未验证

- 真机行为（按 C 开、再按 C 收起、搜索框打字不误关、战斗中被拦）——需重启游戏实测。

## 运行记录（2026-12-10）

- 主工程编译：0 警告 0 错误。
- C#：HotkeyCoreTests 53 断言全绿（含新增 ⑨ 组开/关分流）。
- Python：test_contact_hotkey_contract + test_notice_panel_contract 49 通过。
- 变异验证 3/3 捕获（第一轮 2/3：`if (false)` 变异绕过了宽松断言 →
  契约收紧为整句字面 `if (d.Close) ContactPanelOpener.RequestClose();` 后捕获）。
- 打包：PyInstaller 开发档 exe md5=92aa3a98…；DLL md5=5ad54de1…
- 部署：deploy_runtime.py 成对写入 ModExportData\Mod_Jgmg5L（备份 *_bak_1210_2038_before_deploy）。

## 环境修复（同机 Windows，非本功能但记录在此）

- venv 移出仓库（仓库根=Python 包，`test_log_setup` 架构哨兵会 rglob 撞上 site-packages）。
- 仓库级 `config.json` 从 example 生成并补 `network.request_timeout=120.0`（契约测试读原值）。
- prompts 工作区转 LF + `.gitattributes` 增 `prompts/** text eol=lf`（哨兵契约要求）。
- 依赖快照 `--probe --force` 重采（2468 用例）。
