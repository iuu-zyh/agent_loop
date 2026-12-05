# 2026-12-05 好感负值 / 书籍秘籍不见 / 索要灵石上限

分支：`fix/favor-book-money-probe`

## 三条用户反馈与已确认的根因

1. **好感为负时提升好感，提示"当前好感档位的系数把它吃光了"**
   - `IntimService.IntimBetween` 原来把"读不到"的哨兵设为 `-1`，而好感有 `-300..-1`
     的合法负值域；`ApplyIntim` 用 `before < 0` 判断未知 ⇒ 负好感时**整笔不落刀**，
     `RelationTool` 回读前后值相等 ⇒ `actual_delta=0` ⇒ 渲染层说"系数吃光了"。
   - 已改为 `int.MinValue` 哨兵，并同步 `ApplyIntim` / `PutIntimWithAfter` /
     `EconomyTool` / `NativeActionService` 的判据。

2. **书籍类秘籍在 `inspect_unit(classes=inventory)` 里看不到**
   - 反编 `DataProps.PropsData::NewMartial`（RVA `0x3CEB3B0`）确认：秘籍走
     `New(propsID=0, type=Martial)`，`propsID` **恒为 0**，而 `ItemProps` 没有 0 号行
     ⇒ `propsItem` 为 null。旧代码 `n = p.propsItem.name` 抛异常后直接 `continue`，
     整类秘籍被跳过。
   - 已改为：`propsItem.name` → `propsInfoBase.name`（游戏自身掠夺提示同源）→
     `MartialData.martialInfo.name` 三级取名；类别按 `propsType==Martial(2)` 归"书籍"。
   - 顺带修正类别编号：实际 `ItemProps.type` 为 1丹药 / 2秘籍 / 3装备 / 5材料 /
     6·7·8 其它，**没有 4**。旧代码 4=材料、5=其他，导致材料被塞进"其他"、货币(0)也被
     塞进背包分类。现按实际值映射，货币跳过。

3. **NPC 向玩家索要灵石单次最多 9999**
   - 唯一限制在 `tools/schemas.py` 的 `item_acquire.count.maximum`（模型按 schema 遵守）。
     已放宽到 `99999999`（与 `trade.price` 同量级），`items[].count` 同步放宽。

## 验证

- `dotnet build csharp\AgentLoopBridge.csproj -c Release`：0 错误。
- `pytest tests/test_tool_usage_contract.py tests/test_tool_contract_consistency.py -q`：19 passed。

## 待实机确认（探针已加）

- 新日志 `[Props] 无 ItemProps 行 propsID=… propsType=… 名称=…`（20 条去重封顶）：
  确认秘籍栈能取到书名，且 `inventory` 出现"书籍"分组。
- 负好感下 `add_intim`：看 `[Intim] … 请求+N 实得+M（-X→-Y）` 是否真实变化。
- 灵石索要 >9999：确认确认窗与 `TransferLingshi` 足额转账。

## 未验证

- `propsInfoBase.name` 在秘籍上的实际返回值（静态分析指向游戏自身的展示路径，
  但尚未真机读数）；若为空，第三级 `martialInfo.name` 兜底。
- 材料/其他分类修正后的实际分组效果（未真机抽查）。
