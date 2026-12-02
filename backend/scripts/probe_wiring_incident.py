"""Run the canonical probe-wiring incident and write the shift readback.

Usage (from ``backend/``)::

    python -m scripts.probe_wiring_incident

Produces ``reports/probe-wiring-readback.json`` (full machine-readable
decision) and ``reports/probe-wiring-readback.md`` (the Chinese shift
read-back: stop reasons and the controls involved).  The computation is the
generic domain engine; this script only builds the deterministic fixture and
renders the answer.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.domain.wiring import wiring_code
from src.domain.wiring_scenario import build_scenario
from src.domain.wiring import run_incident

REPORT_DIR = Path(__file__).resolve().parents[1] / "reports"


def _perm_cn(mapping: dict[str, str]) -> str:
    pairs = [f"{recorded.replace('band_', '')}→{true.replace('band_', '')}"
             for recorded, true in mapping.items() if recorded != true]
    return "、".join(pairs) if pairs else "恒等（无对调）"


def render_markdown(report: dict) -> str:
    case = report["case"]
    lines: list[str] = []
    lines.append(f"# 探头换线频带串名 · 班次处置回读（{case.get('case')}）")
    lines.append("")
    lines.append(f"- 标准探头：`{report['standard_probe']['probe_id']}`（标签未换线，五个频带顺序 125/250/500/1000/2000）")
    lines.append(f"- 原交接门槛：`variance_kept ≥ {report['threshold']}`；对照匹配容差 RMSE ≤ {report['tolerance']}")
    lines.append(f"- 对照记录共 {report['summary']['control_total']} 条，其中晚到 {report['summary']['late_control_total']} 条")
    lines.append(f"- 批次 {report['summary']['batch_total']} 个：照发 {report['summary']['continuing']}、"
                 f"重算恢复 {report['summary']['resumed']}、停发 {report['summary']['stopped']}；"
                 f"冻结已签报告 {report['summary']['frozen_signed_reports']} 份；"
                 f"不计入的晚回旧计算 {report['summary']['ignored_stale_computations']} 笔")
    lines.append("")

    lines.append("## 一、所有「舍弃最少对照」的接法")
    lines.append("")
    for decision in report["decisions"]:
        rec = decision["reconciliation"]
        lines.append(f"### {decision['batch_id']}（探头 {decision['probe_id']}）")
        lines.append("")
        lines.append(f"- 全部对照 {rec['control_count']} 条；最少舍弃数 = **{rec['min_discard']}**；"
                     f"达到该最小值的接法共 **{rec['optimal_count']}** 种"
                     f"{'（归属唯一）' if rec['unique'] else '（归属不唯一）'}")
        lines.append(f"- 旧归属：`{decision['old_attribution']['code']}`（{_perm_cn(decision['old_attribution']['mapping'])}）")
        for i, opt in enumerate(rec["optimal_wirings"], 1):
            lines.append(
                f"- 最优接法 {i}：`{opt['code']}`（{_perm_cn(opt['mapping'])}）"
                f"｜保留 {opt['retained_control_count']} 条、舍弃 {opt['discard_count']} 条"
            )
            lines.append(f"  - 保留对照：{', '.join(opt['satisfied_controls']) or '（无）'}")
            lines.append(f"  - 舍弃对照：{', '.join(opt['discarded_controls']) or '（无）'}")
        lines.append("")

    lines.append("## 二、批次处置")
    lines.append("")
    state_cn = {
        "continue_release": "照发（旧归属仍唯一）",
        "resumed": "失效重算后过门槛，恢复交接",
        "held_ambiguous": "停发（等优接法不止一种，归属不唯一）",
        "held_conflict": "停发（新归属重算未过原门槛）",
    }
    for decision in report["decisions"]:
        lines.append(f"### {decision['batch_id']} — {state_cn.get(decision['state'], decision['state'])}")
        lines.append("")
        lines.append(f"- 处置状态：`{decision['state']}`；放行交接：{'是' if decision['release_allowed'] else '否'}")
        if decision["confirmed_wiring"]:
            cw = decision["confirmed_wiring"]
            lines.append(f"- 新确认归属：`{wiring_code(cw)}`")
        for reason in decision["stop_reasons"]:
            lines.append(f"- 停发缘由 `{reason['code']}`：{reason['detail']}")
        if decision["recompute"]:
            r = decision["recompute"]
            gate = "通过" if r["gate_passed"] else "未通过"
            lines.append(
                f"- 按新归属 `{r['code']}` 重算压缩载荷（components={r['components']}）："
                f"variance_kept=**{r['variance_kept']}**（门槛 {r['threshold']}，{gate}）；"
                f"高残差触键 {len(r['review_ids'])} 条"
            )
        frozen = decision.get("frozen_signed_report")
        if frozen:
            lines.append(
                f"- 已签报告留原依据：`{frozen['report_id']}`（run `{frozen['run_id']}`，"
                f"verdict={frozen['verdict']}，原归属 `{frozen['attribution_code']}`，"
                f"原 variance_kept={frozen['variance_kept']}，SHA-256 `{frozen['dataset_sha256'][:16]}…`），"
                "不随新归属改写"
            )
        for stale in decision["stale_computations"]:
            lines.append(
                f"- 晚回旧计算 `{stale['computation_id']}`（绑定 `{stale['bound_code']}`，"
                f"variance_kept={stale['variance_kept']}）：**不计入恢复依据**"
                f"（{stale['ignore_reason']}）"
            )
        lines.append(f"- 涉及对照：{', '.join(decision['involved_control_ids'])}")
        lines.append("")

    lines.append("## 三、停发缘由与涉及对照（回读清单）")
    lines.append("")
    if not report["stopped_batches"]:
        lines.append("当前无停发批次。")
    for item in report["stopped_batches"]:
        codes = "；".join(r["code"] for r in item["stop_reasons"])
        lines.append(f"- **{item['batch_id']}**（探头 {item['probe_id']}，状态 `{item['state']}`）")
        lines.append(f"  - 缘由：{codes}")
        for r in item["stop_reasons"]:
            lines.append(f"    - {r['detail']}")
        lines.append(f"  - 涉及对照（{len(item['involved_control_ids'])} 条）：{', '.join(item['involved_control_ids'])}")
        if item["state"] == "held_ambiguous":
            for opt in item["optimal_wirings"]:
                lines.append(f"    - 等优接法 `{opt['code']}` 舍弃：{', '.join(opt['discarded_controls'])}")
    lines.append("")
    lines.append("## 四、仍照发 / 已恢复 / 冻结与作废记录")
    lines.append("")
    for item in report["continuing_batches"]:
        lines.append(f"- 照发：{item['batch_id']}（{item['probe_id']}，旧归属 {item['old_code']} 仍为唯一最优）")
    for item in report["resumed_batches"]:
        lines.append(f"- 恢复交接：{item['batch_id']}（{item['probe_id']}，{item['old_code']} → {item['new_code']}，"
                     f"重算 variance_kept={item['variance_kept']} ≥ 0.82）")
    for fr in report["frozen_signed_reports"]:
        lines.append(f"- 已签报告冻结留原依据：{fr['report_id']} / {fr['batch_id']}（{fr['basis_code']}，"
                     f"variance_kept={fr['variance_kept']}）")
    for st in report["ignored_stale_computations"]:
        lines.append(f"- 晚回旧计算作废不计：{st['computation_id']} / {st['batch_id']}（{st['bound_code']}）")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    scenario = build_scenario()
    report = run_incident(scenario)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORT_DIR / "probe-wiring-readback.json"
    md_path = REPORT_DIR / "probe-wiring-readback.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")

    s = report["summary"]
    print(f"[probe-wiring] controls={s['control_total']} (late={s['late_control_total']})")
    print(f"[probe-wiring] continue={s['continuing']} resumed={s['resumed']} stopped={s['stopped']} "
          f"frozen={s['frozen_signed_reports']} stale_ignored={s['ignored_stale_computations']}")
    for item in report["stopped_batches"]:
        print(f"[probe-wiring] STOP {item['batch_id']} {item['state']} {item['reason_code']}")
        print(f"    involved: {', '.join(item['involved_control_ids'])}")
    print(f"[probe-wiring] wrote {json_path}")
    print(f"[probe-wiring] wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
