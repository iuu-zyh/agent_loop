# 模组情报（AI 感知其他模组）

> 现状页。决策过程见 [CHANGELOG 2026-12-11](../CHANGELOG.md)。

## 是什么

让玩家决定要不要把"这台游戏装了什么模组"告诉 AI。开启后：

- NPC 上下文多一段 ≤300 字的「模组志」差分段（世界级身份事实，极少变化 → 稳定走缓存）；
- 模型多一个只读工具 `query_mod_intel`（留空列全部 / 给名字或片段查详情）；
- 设置面板标题栏出现「模组」按钮 → 可收缩侧边栏：开关、扫描进度条、已读模组列表（点击看详情）。

## 开关与成本闸

- config 键 `ui.read_other_mods`（默认 False；白名单 + bool 归一已登记）；
- 打开必过确认卡（明说"每回合约多耗 3~8% token"）；
- 关闭 = 段不发 + 工具返回"玩家未开启"——**工具不摘表**（摘表废服务商前缀缓存，
  是架构刻意不做的事，见 dialogue_agent 工具表恒定注释）；
- 数据留在盘上，重开不用重扫。

## 数据链路

```
C# ModIntelScanner（主线程）
  ① g.mod.modLoadData.mods → 游戏原生模组（folderName + isLoad）
  ② <游戏根>/MelonLoader/Mods/*.dll → 插件（文件名 + 文件版本，不加载不反射）
  排除自己 → RPC save_mod_intel
Python ModIntelService → <storage_root>/mod_intel.json（全局，非按存档）
  ≤40 条 / desc≤300 字 / 原子写 / 坏文件空表
  摘要 provider → DialogueAgent 写 raw["mod_intel"] → SystemPrompt「模组志」段
  工具 executor 读同一 service（enabled 由 ChatHub 在 set_config 后同步，单一同步点）
```

刻意不做的：解 `ModExportData.cache`（混淆格式）、跨模组反射内部类型
（IL2CPP 脆、静默失效）。拿不到描述就留空——空描述比编造好。

## UI 约束

侧栏是设置面板 BG 内的运行时覆盖层（零预制件改动、零重打 AB）；
**不用 ScrollRect+RectMask2D**（12-10 定案：该链在本游戏不渲染），
列表手动摆位、超过 12 条给注记；进度条是 `Image.type=Filled` 自制。

## 护栏

`tests/test_mod_intel_store.py`（预算/开关/坏数据）+
`tests/test_mod_intel_contract.py`（工具注册与闸、段注册与顺序、RPC 往返、
装配字面、C# 接线字面、无 ScrollRect 断言）。
