# 探头换线频带串名 · 班次处置回读（probe-wiring-shift-20261202）

- 标准探头：`STD-GRAND-01`（标签未换线，五个频带顺序 125/250/500/1000/2000）
- 原交接门槛：`variance_kept ≥ 0.82`；对照匹配容差 RMSE ≤ 2.0
- 对照记录共 41 条，其中晚到 23 条
- 批次 4 个：照发 1、重算恢复 1、停发 2；冻结已签报告 3 份；不计入的晚回旧计算 1 笔

## 一、所有「舍弃最少对照」的接法

### BAT-ALPHA-01（探头 P-ALPHA）

- 全部对照 8 条；最少舍弃数 = **0**；达到该最小值的接法共 **1** 种（归属唯一）
- 旧归属：`W-0-1-2-4-3`（1000→2000、2000→1000）
- 最优接法 1：`W-0-1-2-4-3`（1000→2000、2000→1000）｜保留 8 条、舍弃 0 条
  - 保留对照：CTL-A-LA01, CTL-A-LA02, CTL-A-ON01, CTL-A-ON02, CTL-A-ON03, CTL-A-ON04, CTL-A-ON05, CTL-A-ON06
  - 舍弃对照：（无）

### BAT-BETA-02（探头 P-BETA）

- 全部对照 11 条；最少舍弃数 = **4**；达到该最小值的接法共 **1** 种（归属唯一）
- 旧归属：`W-1-0-2-3-4`（125→250、250→125）
- 最优接法 1：`W-4-3-2-1-0`（125→2000、250→1000、1000→250、2000→125）｜保留 7 条、舍弃 4 条
  - 保留对照：CTL-B-LA01, CTL-B-LA02, CTL-B-LA03, CTL-B-LA04, CTL-B-LA05, CTL-B-LA06, CTL-B-LA07
  - 舍弃对照：CTL-B-ON01, CTL-B-ON02, CTL-B-ON03, CTL-B-ON04

### BAT-GAMMA-03（探头 P-GAMMA）

- 全部对照 11 条；最少舍弃数 = **7**；达到该最小值的接法共 **2** 种（归属不唯一）
- 旧归属：`W-2-3-4-0-1`（125→500、250→1000、500→2000、1000→125、2000→250）
- 最优接法 1：`W-1-2-3-4-0`（125→250、250→500、500→1000、1000→2000、2000→125）｜保留 4 条、舍弃 7 条
  - 保留对照：CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04
  - 舍弃对照：CTL-C-ON01, CTL-C-ON02, CTL-C-ON03, CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04
- 最优接法 2：`W-4-0-1-2-3`（125→2000、250→125、500→250、1000→500、2000→1000）｜保留 4 条、舍弃 7 条
  - 保留对照：CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04
  - 舍弃对照：CTL-C-ON01, CTL-C-ON02, CTL-C-ON03, CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04

### BAT-DELTA-04（探头 P-DELTA）

- 全部对照 11 条；最少舍弃数 = **5**；达到该最小值的接法共 **1** 种（归属唯一）
- 旧归属：`W-0-2-1-3-4`（250→500、500→250）
- 最优接法 1：`W-3-4-0-1-2`（125→1000、250→2000、500→125、1000→250、2000→500）｜保留 6 条、舍弃 5 条
  - 保留对照：CTL-D-LA01, CTL-D-LA02, CTL-D-LA03, CTL-D-LA04, CTL-D-LA05, CTL-D-LA06
  - 舍弃对照：CTL-D-ON01, CTL-D-ON02, CTL-D-ON03, CTL-D-ON04, CTL-D-ON05

## 二、批次处置

### BAT-ALPHA-01 — 照发（旧归属仍唯一）

- 处置状态：`continue_release`；放行交接：是
- 新确认归属：`W-0-1-2-4-3`
- 已签报告留原依据：`RPT-ALPHA-01`（run `RUN-ALPHA-01`，verdict=approve，原归属 `W-0-1-2-4-3`，原 variance_kept=0.99772，SHA-256 `dad046263bd639f6…`），不随新归属改写
- 涉及对照：CTL-A-LA01, CTL-A-LA02

### BAT-BETA-02 — 失效重算后过门槛，恢复交接

- 处置状态：`resumed`；放行交接：是
- 新确认归属：`W-4-3-2-1-0`
- 按新归属 `W-4-3-2-1-0` 重算压缩载荷（components=2）：variance_kept=**0.995856**（门槛 0.82，通过）；高残差触键 6 条
- 已签报告留原依据：`RPT-BETA-01`（run `RUN-BETA-01`，verdict=approve，原归属 `W-1-0-2-3-4`，原 variance_kept=0.995856，SHA-256 `030035e418f7043b…`），不随新归属改写
- 晚回旧计算 `CALC-BETA-OLD-LATE`（绑定 `W-1-0-2-3-4`，variance_kept=0.995856）：**不计入恢复依据**（late_returned_old_computation_not_counted）
- 涉及对照：CTL-B-LA01, CTL-B-LA02, CTL-B-LA03, CTL-B-LA04, CTL-B-LA05, CTL-B-LA06, CTL-B-LA07, CTL-B-ON01, CTL-B-ON02, CTL-B-ON03, CTL-B-ON04

### BAT-GAMMA-03 — 停发（等优接法不止一种，归属不唯一）

- 处置状态：`held_ambiguous`；放行交接：否
- 停发缘由 `late_controls_conflict`：Late controls (8 records: CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04, CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04) make the wiring path conflict; minimum discard is 7 across 2 optimal wiring(s).
- 停发缘由 `multiple_minimum_discard_wirings`：2 wirings all discard exactly 7 controls; attribution is not unique, so no single compression basis is confirmed.
- 已签报告留原依据：`RPT-GAMMA-01`（run `RUN-GAMMA-01`，verdict=approve，原归属 `W-2-3-4-0-1`，原 variance_kept=0.996643，SHA-256 `097396fbe5b72443…`），不随新归属改写
- 涉及对照：CTL-C-ON01, CTL-C-ON02, CTL-C-ON03, CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04, CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04

### BAT-DELTA-04 — 停发（新归属重算未过原门槛）

- 处置状态：`held_conflict`；放行交接：否
- 新确认归属：`W-3-4-0-1-2`
- 停发缘由 `late_controls_conflict`：Late controls (6 records: CTL-D-LA01, CTL-D-LA02, CTL-D-LA03, CTL-D-LA04, CTL-D-LA05, CTL-D-LA06) make the wiring path conflict; minimum discard is 5 across 1 optimal wiring(s).
- 停发缘由 `new_attribution_below_threshold`：Recomputed under new attribution W-3-4-0-1-2: variance_kept=0.444526 < original threshold 0.82; handoff does not resume.
- 按新归属 `W-3-4-0-1-2` 重算压缩载荷（components=2）：variance_kept=**0.444526**（门槛 0.82，未通过）；高残差触键 6 条
- 涉及对照：CTL-D-LA01, CTL-D-LA02, CTL-D-LA03, CTL-D-LA04, CTL-D-LA05, CTL-D-LA06, CTL-D-ON01, CTL-D-ON02, CTL-D-ON03, CTL-D-ON04, CTL-D-ON05

## 三、停发缘由与涉及对照（回读清单）

- **BAT-GAMMA-03**（探头 P-GAMMA，状态 `held_ambiguous`）
  - 缘由：late_controls_conflict；multiple_minimum_discard_wirings
    - Late controls (8 records: CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04, CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04) make the wiring path conflict; minimum discard is 7 across 2 optimal wiring(s).
    - 2 wirings all discard exactly 7 controls; attribution is not unique, so no single compression basis is confirmed.
  - 涉及对照（11 条）：CTL-C-ON01, CTL-C-ON02, CTL-C-ON03, CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04, CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04
    - 等优接法 `W-1-2-3-4-0` 舍弃：CTL-C-ON01, CTL-C-ON02, CTL-C-ON03, CTL-C2-LA01, CTL-C2-LA02, CTL-C2-LA03, CTL-C2-LA04
    - 等优接法 `W-4-0-1-2-3` 舍弃：CTL-C-ON01, CTL-C-ON02, CTL-C-ON03, CTL-C1-LA01, CTL-C1-LA02, CTL-C1-LA03, CTL-C1-LA04
- **BAT-DELTA-04**（探头 P-DELTA，状态 `held_conflict`）
  - 缘由：late_controls_conflict；new_attribution_below_threshold
    - Late controls (6 records: CTL-D-LA01, CTL-D-LA02, CTL-D-LA03, CTL-D-LA04, CTL-D-LA05, CTL-D-LA06) make the wiring path conflict; minimum discard is 5 across 1 optimal wiring(s).
    - Recomputed under new attribution W-3-4-0-1-2: variance_kept=0.444526 < original threshold 0.82; handoff does not resume.
  - 涉及对照（11 条）：CTL-D-LA01, CTL-D-LA02, CTL-D-LA03, CTL-D-LA04, CTL-D-LA05, CTL-D-LA06, CTL-D-ON01, CTL-D-ON02, CTL-D-ON03, CTL-D-ON04, CTL-D-ON05

## 四、仍照发 / 已恢复 / 冻结与作废记录

- 照发：BAT-ALPHA-01（P-ALPHA，旧归属 W-0-1-2-4-3 仍为唯一最优）
- 恢复交接：BAT-BETA-02（P-BETA，W-1-0-2-3-4 → W-4-3-2-1-0，重算 variance_kept=0.995856 ≥ 0.82）
- 已签报告冻结留原依据：RPT-ALPHA-01 / BAT-ALPHA-01（W-0-1-2-4-3，variance_kept=0.99772）
- 已签报告冻结留原依据：RPT-BETA-01 / BAT-BETA-02（W-1-0-2-3-4，variance_kept=0.995856）
- 已签报告冻结留原依据：RPT-GAMMA-01 / BAT-GAMMA-03（W-2-3-4-0-1，variance_kept=0.996643）
- 晚回旧计算作废不计：CALC-BETA-OLD-LATE / BAT-BETA-02（W-1-0-2-3-4）
