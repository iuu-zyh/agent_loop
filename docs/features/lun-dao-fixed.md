# 论道静默失败（`lun_dao` + `movement`）—— 结论与现状

> **一句话**：不是论道坏了，是**传送把 NPC 当月的行动预算扣光了**，他付不起论道要的 5 天；
> 而 `ActionStart` 把 `CreateAction` 的返回码**丢掉了**，所以既没界面也没提示。
>
> 完整排查过程（含七次误判）封档在
> [`docs/archive/2026-10-22-论道静默失败/排查过程.md`](../archive/2026-10-22-论道静默失败/排查过程.md)，
> 根因+修法原文在 [`2026-10-23-lun-dao-bug-fixed.md`](../archive/2026-10-22-论道静默失败/修法与清理.md)。
> **不建议先读那两份**，读本文就够。

---

## 1. 三层因果

| # | 环节 | 事实 |
|---|---|---|
| ① | 传送用错了 API | `movement:teleport` / `summon` 走的是 `UnitActionMoveNPC` / `UnitActionMovePlayer`——**走路**动作 |
| ② | 走路按距离收天数，瞬移分支也不免 | `Init` 按两点距离算 `day`（61 格 ⇒ **15 天**）；`Create` **只看 `day > 0` 就扣**，不管 `OnCreate` 走的是瞬移还是真赶路 |
| ③ | 论道准入看天数 | `Discovery.IsCreate` → `IsDayCost(costDay=5)`；**两道闸**：① 该 NPC 的 `residueDay < 5`；② 本月剩余天数 `roundDayResidue == 0`（月末最后一天）。任一成立都返回 `1` ⇒ 拒绝 |

### 1.1 两道闸（11-27 补反编，纠正旧文的"已证伪"）

`UnitActionBase::IsDayCost` @RVA `0x35083E0` 完整逻辑：

```asm
; ① 余额闸（action.unit 不是玩家时）
183508451: cmp  [rax+0x38], edi     ; unitData.residueDay vs day(=costDay=5)
183508454: jl   0x183508501         ; 不够 → return 1

; ② 月界闸（两条分支都会走到）
183508479: call 0x182A273F0         ; get_roundDayResidue()
183508480: jne  0x183508486         ; 不为 0 → 放行
183508482: test edi, edi
183508484: jg   0x183508501         ; 为 0（月末）且 day>0 → return 1
```

而 `WorldRunMgr.get_roundDayResidue` @RVA `0x2A273F0` 是 `Clamp(roundDayMax - roundDay, 0, roundDayMax)`，即**本月还剩几天**：

- 月初 `roundDay=0` ⇒ residue 接近满值（29/30），第二道闸**不触发**
- 月末 `roundDay=roundDayMax` ⇒ residue=0，任何需要天数的动作都被拒

⇒ 旧文把"整月边界"整条标成已证伪是**过头了**：它在 10-22 那次样本里不是原因（余额先不够），但闸本身真实存在。论道在**月末最后一天必败**，哪怕余暇充足。

⇒ `UnitInfoData.residueDay`（+0x38）是**每个单位各自的额度**，由每月 `WorldUnitBase::RoundStart(int day)` 写入入参，不是固定常数。11-27 有玩家读到 **55 天**，说明 15 只是当时那个 NPC 的值，不能当通用满值。

**真机验收（12-05，5年3月31日，月末）**：

```
[AiAction] lun_dao 尝试：他的当月余暇=32，需要 5，本月剩余=0 天（roundDay=30）
[AiAction] lun_dao 被拒：他的当月余暇=32，论道需要 5，本月剩余=0 天（roundDay=30）
[AiAction] lun_dao 完成回调 ok=False
```

余暇 32 ≥ 5（第一道闸放行）、本月剩余 0（第二道闸拒绝），与反编顺序一致。同一存档 3 月 1 日（`roundDay=0`、剩余 30）余暇 37 时论道成功。失败不扣余暇（32→32），重复尝试不会越试越少。

⇒ 因此「用户报余暇 55 仍失败」的准确解释是**撞了月末闸**，不是余暇不足；文案与日志必须同时给出这两个数，才能一次分清。


**静默的来源是第 ③ 步之外的第四件事**：`WorldUnitAIAction1037::ActionStart`@0x45E2210 调完
`npc.CreateAction(discovery)` **直接 ret，返回码完全不看** —— 只有我们挂的 `onEndCall` 被调成 `false`。

## 2. 为什么"手动点能成功、工具调用失败"

两条路都调 `CreateAction`，但 `IsDayCost` 读的是 **`action.unit`**（由 `Init(unit)` 写入），不是接收者：

| 路径 | 入口 | `action.unit` | 查谁的天数 |
|---|---|---|---|
| 面板手动 | `UINPCInfoUnitInfo.<InitMeum>b__19`@0x33601DE | **玩家** | 玩家的（够）⇒ 放行 |
| 工具调用 | `ActionStart`@0x1845e22ee | **NPC 自己** | 江宇文的（0）⇒ 拒 |

用户那句「同一个 NPC、同一个位置，手动点成功、工具失败」就是这条差异的全部。

## 3. 修法与四道保险

`teleport` / `summon` 改走 `UnitActionSetPoint`（`day` 恒 0、`OnCreate` 里
`UnitInfoData::SetPoint` 维护格子索引、自带 12 条校验）；`travel` **保持不动**（真赶路扣天数合理）。

配套四道：

1. `residueDay` 前后对比；
2. 回读 `pointX/pointY` 复核，不到位就 `Fail`；
3. 日志自证 `residueDay 15→15（未扣天数 ✓）` / `（★ 天数被改了，异常）`；
4. 返回值带 `day_cost = before - after`。

## 4. 现状

**已修复并真机验证通过**：`residueDay 15→15`、`code=0`、三枚选项按钮、
页 `22821→22834→22841→22833` 全跑通、`ok=True`。

**护栏**（改这里之前先看这几条断言）：

| 断言 | 钉的是什么 |
|---|---|
| `test_actionstart_false_is_not_reported_as_player_refusal` | 不许把 `CreateAction` 失败说成"玩家婉拒或中途离开" |
| `test_ok_false_text_mentions_the_real_cause` | 话术必须含「引擎没有接受」+（余暇/天数）；不许把**那次样本**的四个误判写回（整月边界 / 跨日 / 走到你跟前 / 没走到）。注意：整月边界与跨日是**引擎里真实存在的第二道闸**，只是不是 10-22 那次失败的原因，详见 §1.1 |
| `test_native_refuse_why_probes_round_day_residue` | 兜底诊断必须探 `residueDay` |
| `test_native_refuse_why_does_not_claim_energy_without_evidence` | 没有两个数就不许说"精力不足" |
| `test_tool_contract_consistency` 的 `"movement": [..., "UnitActionSetPoint"]` | 传送不许退回走路动作 |

**一条通用纪律**（从这里学到的，已写进测试注释）：
**文案会直接进模型上下文**。"他还没能站到你面前"这类话模型会当真，随后自己编解释。
所以话术里的每一句归因都要有证据，没有就只说"引擎没有接受"。

## 5. 探针去留

这次排查临时装的 6 个探针类（`IsCreateProbe` / `GridProbe` / `AiActionMove` / `AiActionProbe` /
`MovePointProbe` / `DiscoveryIsCreateProbe` / `CreateActionProbe` / `MoveNpcOnCreateProbe` /
`SetPointIsCreateProbe` / `MoveNpcIsCreateProbe`，共 421 行）**已整体删除**，
连 `ModMain` 的六项补丁自检块与 `ToolExecutor` 的三处探针调用一起清掉，
二进制里按类名搜（UTF-8 + UTF-16-LE）全部 0 命中。

反面钉子：`test_move_probe_is_gone` 盯着 `LogAiActionMoveProbe(` / `LogAiActionEnergyProbe(` /
`LogGridProbe(` 不许再出现在执行路径里。**要重新加探针，先改那条文档和那个断言。**

---

## 6. 相关代码

| 关注点 | 文件 |
|---|---|
| 修法落点（改走 `UnitActionSetPoint`） | `csharp/tools/NativeActionService.cs` |
| 返回码不再被丢弃 | `csharp/app/ModMain.cs`（`ActionStart` 附近） |
| 四道保险 | 见本文 §3；断言在 `tests/test_action_refusal_contract.py` |
| 探针（已清理） | 反面钉子 `test_move_probe_is_gone` |

> 完整排查（七次误判 + 反编证据）在
> [`docs/archive/2026-10-22-论道静默失败/排查过程.md`](../archive/2026-10-22-论道静默失败/排查过程.md)，
> 根因与修法原文在同目录 `修法与清理.md`。
