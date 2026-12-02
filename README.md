# 钢琴整音频带压缩

木阶音乐厅整音室的纯后端工作流。汇总不同琴槌触键下五个频带能量，给外场探头降低回传的维度。交付解释方差、频带载荷和需要复测的高重构残差触键。

## 本机启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl --fail http://127.0.0.1:18234/healthz
curl --fail http://127.0.0.1:18234/api/workflow
```

直接访问 API 使用端口 19234，通过网关使用 18234，PostgreSQL 映射至 17734。所有对外端口绑定到回环地址。`/openapi.json` 提供请求与响应结构。Redis、PostgreSQL、API、后台作业和 Nginx 网关各自带健康检查。

首次启动会按 `SEED_DEMO=true` 准备 `grand-piano-a15.csv` 的合成观测及三种角色。可在容器里执行 `docker compose exec -T backend python -m scripts.seed_demo` 重跑装载。密码 `Local-piano-2026!` 仅供本地演示。非演示部署应设置独立的 `JWT_SECRET` 和 `POSTGRES_PASSWORD`，禁用 `SEED_DEMO`，并按部署环境配置 TLS。手工清理使用 `docker compose down`。只有明确要清除本地数据时才加 `-v`。

| 用户 | 角色权限 |
|---|---|
| analyst | 导入观测、提交计算、浏览并下载已发布产物 |
| reviewer | 审核门槛、记录最终结论、读取审计、下载已发布产物 |
| reader | 查看观测、运行摘要和已发布产物 |

## 按班次交接

1. 分析员在 08:30 从 `POST /api/auth/login` 获得令牌。
2. 值班员通过 `GET /api/hammer-sweeps` 定位 `grand-piano-a15.csv`。自有批次通过 `POST /api/hammer-sweeps` 以名称和 JSON 行导入。CSV 文件通过 `POST /api/hammer-sweeps/csv?name=<文件名>` 上传，请求类型为 `text/csv`。
3. 通过 `POST /api/runs` 提交 `dataset_id` 及可选 `parameters`。重复请求复用 `Idempotency-Key`。
4. 运行从 `queued` 进入 `running`，最终保存 `succeeded` 或 `failed`。使用 `GET /api/runs/{id}` 获取结果。通过 `GET /api/runs/{id}/triage` 分页取得待复核项。
5. 审核员检查 主成分分析 PCA 指标 `variance_kept`。门槛为 ≥ 0.82，低质量输出只能拒绝。
6. 审核员向 `PUT /api/runs/{id}/review` 写入 `approve` 或 `reject` 及说明。
7. 下游从 `GET /api/runs/{id}/release` 取带输入 SHA-256 的发布清单，并从同前缀的 `release.csv` 获取观测级或特征级交付。

登录请求样例

```bash
curl --fail http://127.0.0.1:18234/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"analyst","password":"Local-piano-2026!"}'
```

后续请求需提供 `Authorization: Bearer <access_token>`。读接口使用 `limit`、`offset` 分页。数据名称在同一工程内唯一，重复上传相同内容返回同一批次 ID。

## 换线探头的频带归属与对照冲突处置

外场探头换过线后，五个频带名（`band_125…band_2000`）会印到错误的物理通道上。系统把一条接线路径表示为 5 个频带的一个排列 `w`（`w[j]` 是第 `j` 个记录通道实际承载的标准频带序号），共 `5! = 120` 种，全部精确枚举，不做启发式猜测。

同一次琴槌触键由换线探头与标准探头 `STD-GRAND-01` 各测一条五频带能量向量，构成一条**对照记录**；单条对照只给出可能配对，跨批次把全部对照对到同一标准探头后，按 RMSE 容差（默认 2.0）判定某接法能否解释该对照。晚到对照让路径冲突时，对每个接法统计无法解释、必须舍弃的对照数，返回**舍弃数最少的全部接法**（可能不止一种）。批次处置口径与任务交接一致：

- 旧归属在加入晚到对照后仍是**唯一**最少舍弃接法 → 批次照发（`continue_release`）。
- 最少舍弃接法有多种、归属不唯一 → 批次停发（`held_ambiguous`），回读列出全部等优接法及各自舍弃的对照。
- 出现唯一新归属、旧归属被推翻 → 批次停发并按新归属重算 PCA 压缩载荷；`variance_kept ≥ 0.82` 原门槛才恢复交接（`resumed`），否则继续停发（`held_conflict`）。
- 已签署报告永不改写，始终保留原归属、原指标与输入 SHA-256 依据（`frozen_signed_report`）；冲突后才晚回、仍绑定旧归属的旧计算一律标记 `ignored`，不作为恢复依据。

| 端点 | 角色 | 说明 |
|---|---|---|
| `POST /api/wiring/cases` | analyst | 建对账案例，给定 `name`、`threshold`（默认 0.82）、`tolerance`（默认 2.0） |
| `GET /api/wiring/cases` / `/{id}` | 任意登录用户 | 案例列表 / 详情（对照数、决策数、决策快照） |
| `POST /api/wiring/cases/{id}/controls` | analyst | 批量入账同次触键对照；按 `(case, control_id)` 幂等 upsert；案例已决策后拒绝新入账（`case_decided`） |
| `GET /api/wiring/cases/{id}/controls` | 任意登录用户 | 按入账序号回读对照 |
| `POST /api/wiring/cases/{id}/assess` | analyst | 提交各批次（`old_wiring`、可选内联 `rows` 或 `dataset_id`、`signed_report`、`late_computations`），枚举全部最优接法、执行批次政策与门槛重算，持久化决策快照 |
| `GET /api/wiring/cases/{id}/readback` | 任意登录用户 | 回读停发缘由与涉及对照、全部等优接法、冻结报告与作废旧计算 |

核心纯逻辑在 `backend/src/domain/wiring.py`（排列枚举、对照打分、最少舍弃枚举、批次政策、PCA 重算），确定性演练场景在 `backend/src/domain/wiring_scenario.py`，表结构见 `backend/migrations/003_probe_wiring.sql`。

### 内置班次演练的回读结论（固定种子 20261202，41 条对照 / 23 条晚到）

运行 `cd backend && python -m scripts.probe_wiring_incident` 会复现整起事件并写出 `backend/reports/probe-wiring-readback.json` 与 `.md`；`python -m scripts.seed_wiring_case` 可把同一案例载入 PostgreSQL（`SEED_DEMO=true` 启动时自动装载）。结果：

- `BAT-ALPHA-01`（P-ALPHA，旧接法 `W-0-1-2-4-3`，1000↔2000）：8 条对照全部满足、最少舍弃 0、接法唯一 → **照发**；已签 `RPT-ALPHA-01`（variance_kept=0.99772）留原依据。
- `BAT-BETA-02`（P-BETA，旧 `W-1-0-2-3-4`，125↔250）：晚到 7 条支持反序路径 `W-4-3-2-1-0`；全局最少舍弃 **4**（恰好舍弃 4 条 on-time 对照 `CTL-B-ON01..04`），最优接法唯一 → 按新归属重算 variance_kept=0.995856 ≥ 0.82 → **恢复交接**；已签 `RPT-BETA-01` 冻结；晚回旧计算 `CALC-BETA-OLD-LATE`（绑旧接法）**不计**。
- `BAT-GAMMA-03`（P-GAMMA，旧 `W-2-3-4-0-1`）：8 条晚到对照平分两支，**两种接法并列最少舍弃 7**：`W-1-2-3-4-0`（舍弃 `CTL-C-ON01..03` 与 `CTL-C2-LA01..04`）与 `W-4-0-1-2-3`（舍弃 `CTL-C-ON01..03` 与 `CTL-C1-LA01..04`）→ 归属不唯一，**停发**；已签 `RPT-GAMMA-01`（0.996643）留原依据。
- `BAT-DELTA-04`（P-DELTA，旧 `W-0-2-1-3-4`）：唯一新接法 `W-3-4-0-1-2`，最少舍弃 5（`CTL-D-ON01..05`）；按新归属重算 variance_kept=**0.444526 < 0.82** → **停发（门槛未过）**；该批旧计算本就因未过门槛被拒，无已签报告。

当前停发批次为 `BAT-GAMMA-03`（`multiple_minimum_discard_wirings`，涉及 11 条对照）与 `BAT-DELTA-04`（`new_attribution_below_threshold`，涉及 11 条对照）；完整清单见生成的回读报告与 `GET /api/wiring/cases/{id}/readback`。说明：对标准化 PCA，频带列置换不改变解释方差谱，换线纠正改变的是带名载荷与归属依据；门槛仍是每批重算必须满足的原验收线。

## 观测与算法

每行均需提供批次内唯一的 `id`。范围、参数默认值和错误由 `/api/workflow` 与 API 共同约束。

| 字段 | 输入范围 |
|---|---|
| `band_125` | 0–100 |
| `band_250` | 0–100 |
| `band_500` | 0–100 |
| `band_1000` | 0–100 |
| `band_2000` | 0–100 |

调优字段为 `components`。可查阅 `backend/src/domain/algorithm.py` 中的拟合、指标和导出字段。`fixture.py` 固定模拟数据随机种子，作业保存输入哈希及算法参数。演示数据用于验证代码和交接流程，门槛为该模拟团队的验收设置。

## 源码

- `backend/src/domain/` 定义观测、算法、复核门槛和样本。
- `backend/src/routes/`、`schemas/`、`services/`、`models/` 分别处理 HTTP、数据结构、业务和查询。
- `backend/src/worker.py` 执行后台任务。PostgreSQL 保存队列和领取租约，Redis 加速唤醒并执行请求配额。
- `backend/migrations/` 保存数据库约束。角色、作业状态及审核枚举同时见 `backend/src/enums.py`。

本地开发可在宿主机运行 Python 3.11。安装 `backend/requirements.txt` 并设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET` 后，在 `backend/` 执行 `uvicorn src.app:app` 及 `python -m src.worker`。也可以直接通过 Compose 验证完整工作流。

License: MIT
