"""Deterministic canonical incident for the probe-wiring reconciliation.

The fixture is a self-contained shift story:

* one standard probe ``STD-GRAND-01`` with canonical band labels;
* four field probes / batches whose cables were swapped (each has an old
  attribution concluded from the on-time same-keystroke controls);
* a late wave of control records that creates wiring-path conflicts;
* already signed reports frozen on their original basis;
* one late-returned old-attribution computation that must not count.

All numbers are generated from a fixed seed; the solver is the generic
:mod:`src.domain.wiring` engine and the old attributions / signed metrics are
computed by that engine, so the scenario never hard-codes an answer.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from src.domain.algorithm import BANDS
from src.domain.wiring import (
    MATCH_TOLERANCE,
    attribute_early,
    compression_load,
    relabel_rows,
    wiring_code,
)

SCENARIO_SEED = 20261202
CASE_NAME = "probe-wiring-shift-20261202"
THRESHOLD = 0.82
COMPONENTS = 2
ROW_COUNT_STRONG = 120
ROW_COUNT_WEAK = 120

# Canonical band profiles for the shared same-keystroke control events.  The
# levels are deliberately well separated so a correct wiring is unambiguous
# once several strikes are pooled.
_BAND_LEVELS = np.array([56.0, 44.0, 37.0, 29.0, 21.0])
_EVENT_COUNT = 24


def _event_vectors(rng: np.random.Generator) -> list[list[float]]:
    vectors = []
    for event in range(_EVENT_COUNT):
        phase = event * 1.37
        jitter = 3.2 * np.sin(phase + np.arange(5) * 1.9)
        value = _BAND_LEVELS + jitter + rng.normal(0.0, 0.35, 5)
        vectors.append(np.clip(value, 4.0, 96.0).round(3).tolist())
    return vectors


def _strong_sweep(rng: np.random.Generator, n: int, prefix: str) -> list[dict[str, Any]]:
    """Two dominant latent factors -> PCA(2) keeps well above 0.82."""
    loadings = np.array([
        [16.0, -5.0],
        [13.0, -6.0],
        [15.0, 8.0],
        [9.0, 16.0],
        [7.0, 18.0],
    ])
    base = np.array([42.0, 44.0, 47.0, 32.0, 27.0])
    rows = []
    for i in range(n):
        latent = rng.normal(0.0, 1.0, 2)
        values = np.clip(base + loadings @ latent + rng.normal(0.0, 0.55, 5), 0.0, 100.0)
        rows.append({"id": f"{prefix}-s-{i + 1:03d}",
                     **{band: round(float(v), 3) for band, v in zip(BANDS, values)}})
    return rows


def _weak_sweep(rng: np.random.Generator, n: int, prefix: str) -> list[dict[str, Any]]:
    """Five near-independent band factors -> PCA(2) stays below 0.82."""
    rows = []
    for i in range(n):
        factors = rng.normal(0.0, 1.0, 5)
        values = np.clip(40.0 + 13.0 * factors + rng.normal(0.0, 1.2, 5), 0.0, 100.0)
        rows.append({"id": f"{prefix}-s-{i + 1:03d}",
                     **{band: round(float(v), 3) for band, v in zip(BANDS, values)}})
    return rows


def _recorded_rows(canonical_rows: list[dict[str, Any]], old_w: tuple[int, ...]) -> list[dict[str, Any]]:
    """Permute canonical columns into the probe's crossed recorded labels."""
    recorded = []
    for row in canonical_rows:
        values = [float(row[b]) for b in BANDS]  # canonical order
        out: dict[str, Any] = {"id": row["id"]}
        for recorded_index, canonical_index in enumerate(old_w):
            out[BANDS[recorded_index]] = values[canonical_index]
        recorded.append(out)
    return recorded


def _control(cid: str, event_id: str, probe_id: str, wave: str, seq: int,
             standard: list[float], evidence_w: tuple[int, ...],
             rng: np.random.Generator) -> dict[str, Any]:
    """Build one same-keystroke control whose probe side follows ``evidence_w``."""
    s = np.asarray(standard, dtype=float)
    # recorded column j carries canonical band evidence_w[j]
    recorded = s[list(evidence_w)] + rng.normal(0.0, 0.45, 5)
    return {
        "control_id": cid,
        "event_id": event_id,
        "probe_id": probe_id,
        "wave": wave,
        "arrived_seq": seq,
        "recorded": np.clip(recorded, 0.0, 100.0).round(3).tolist(),
        "standard": [round(float(v), 3) for v in s],
    }


# Wiring plans (tuples map recorded BANDS index -> canonical BANDS index).
W_A_OLD = (0, 1, 2, 4, 3)   # Alpha: 1000 <-> 2000
W_B_OLD = (1, 0, 2, 3, 4)   # Beta: 125 <-> 250
W_B_NEW = (4, 3, 2, 1, 0)   # Beta late path: full reversal
W_C_OLD = (2, 3, 4, 0, 1)   # Gamma early cycle
W_C_NEW_1 = (1, 2, 3, 4, 0) # Gamma late branch one
W_C_NEW_2 = (4, 0, 1, 2, 3) # Gamma late branch two (exact tie)
W_D_OLD = (0, 2, 1, 3, 4)   # Delta: 250 <-> 500
W_D_NEW = (3, 4, 0, 1, 2)   # Delta late path


def build_scenario(tolerance: float = MATCH_TOLERANCE) -> dict[str, Any]:
    rng = np.random.default_rng(SCENARIO_SEED)
    events = _event_vectors(rng)

    controls: list[dict[str, Any]] = []
    seq = 0

    def add_group(probe: str, prefix: str, wave: str, count: int, w: tuple[int, ...],
                  event_offset: int) -> list[str]:
        nonlocal seq
        ids = []
        for k in range(count):
            seq += 1
            event_index = (event_offset + k) % _EVENT_COUNT
            cid = f"CTL-{prefix}-{wave[:2].upper()}{k + 1:02d}"
            controls.append(_control(cid, f"KEV-{event_index + 1:02d}", probe, wave, seq,
                                     events[event_index], w, rng))
            ids.append(cid)
        return ids

    # Alpha: old path confirmed by both waves -> stays unique.
    a_early = add_group("P-ALPHA", "A", "on_time", 6, W_A_OLD, 0)
    a_late = add_group("P-ALPHA", "A", "late", 2, W_A_OLD, 10)

    # Beta: early old path (4) vs a heavier late path (7) -> unique new optimum.
    b_early = add_group("P-BETA", "B", "on_time", 4, W_B_OLD, 2)
    b_late = add_group("P-BETA", "B", "late", 7, W_B_NEW, 6)

    # Gamma: early old cycle (3) vs two balanced late branches (4+4) -> tie.
    c_early = add_group("P-GAMMA", "C", "on_time", 3, W_C_OLD, 4)
    c_late1 = add_group("P-GAMMA", "C1", "late", 4, W_C_NEW_1, 8)
    c_late2 = add_group("P-GAMMA", "C2", "late", 4, W_C_NEW_2, 14)

    # Delta: early old path (5) vs heavier late path (6); weak batch gate.
    d_early = add_group("P-DELTA", "D", "on_time", 5, W_D_OLD, 6)
    d_late = add_group("P-DELTA", "D", "late", 6, W_D_NEW, 12)

    def early_controls(probe: str) -> list[dict[str, Any]]:
        return [c for c in controls if c["probe_id"] == probe and c["wave"] == "on_time"]

    def signed_report(report_id: str, run_id: str, batch_id: str, rows: list[dict[str, Any]],
                      w: tuple[int, ...], note: str) -> dict[str, Any]:
        load = compression_load(rows, w, {"components": COMPONENTS})
        digest = __import__("src.domain.wiring", fromlist=["basis_digest"]).basis_digest(
            batch_id, rows, w, COMPONENTS)
        return {
            "report_id": report_id,
            "run_id": run_id,
            "batch_id": batch_id,
            "verdict": "approve",
            "note": note,
            "attribution_code": wiring_code(w),
            "wiring": list(w),
            "variance_kept": load["variance_kept"],
            "threshold": THRESHOLD,
            "dataset_sha256": digest,
            "signed_at": "2026-11-30T16:40:00+08:00",
            "basis": "reviewer approved successful PCA run on the on-time attribution",
        }

    # Batch rows: strong structure for A/B/C, weak for D.  Rows are stored in
    # the recorded (crossed) label order produced under each old attribution.
    rng_rows = np.random.default_rng(SCENARIO_SEED + 1)
    a_canon = _strong_sweep(rng_rows, ROW_COUNT_STRONG, "BAT-ALPHA-01")
    a_rows = _recorded_rows(a_canon, W_A_OLD)
    b_canon = _strong_sweep(rng_rows, ROW_COUNT_STRONG, "BAT-BETA-02")
    b_rows = _recorded_rows(b_canon, W_B_OLD)
    c_canon = _strong_sweep(rng_rows, ROW_COUNT_STRONG, "BAT-GAMMA-03")
    c_rows = _recorded_rows(c_canon, W_C_OLD)
    d_canon = _weak_sweep(rng_rows, ROW_COUNT_WEAK, "BAT-DELTA-04")
    d_rows = _recorded_rows(d_canon, W_D_OLD)

    a_attr = attribute_early(early_controls("P-ALPHA"), tolerance)
    b_attr = attribute_early(early_controls("P-BETA"), tolerance)
    c_attr = attribute_early(early_controls("P-GAMMA"), tolerance)
    d_attr = attribute_early(early_controls("P-DELTA"), tolerance)
    for name, attr in (("A", a_attr), ("B", b_attr), ("C", c_attr), ("D", d_attr)):
        if not attr["unique"]:
            raise RuntimeError(f"Fixture broken: early attribution for probe {name} is not unique: {attr}")
    if tuple(a_attr["wiring"]) != W_A_OLD or tuple(b_attr["wiring"]) != W_B_OLD \
            or tuple(c_attr["wiring"]) != W_C_OLD or tuple(d_attr["wiring"]) != W_D_OLD:
        raise RuntimeError("Fixture broken: early attribution drifts from planned old wiring.")

    a_report = signed_report("RPT-ALPHA-01", "RUN-ALPHA-01", "BAT-ALPHA-01", a_rows, W_A_OLD,
                            "Alpha 批在旧归属下 PCA 解释方差达标，审核通过并已发布。")
    b_report = signed_report("RPT-BETA-01", "RUN-BETA-01", "BAT-BETA-02", b_rows, W_B_OLD,
                             "Beta 批旧归属报告已签；晚到对照入账后该依据冻结留档。")
    c_report = signed_report("RPT-GAMMA-01", "RUN-GAMMA-01", "BAT-GAMMA-03", c_rows, W_C_OLD,
                             "Gamma 批旧归属报告已签；晚到对照出现两条等优接法。")
    d_old_load = compression_load(d_rows, W_D_OLD, {"components": COMPONENTS})

    batches = [
        {
            "batch_id": "BAT-ALPHA-01", "batch_name": "grand-piano-a15-alpha",
            "probe_id": "P-ALPHA", "rows": a_rows, "parameters": {"components": COMPONENTS},
            "old_attribution": {"wiring": list(W_A_OLD)},
            "signed_report": a_report, "late_computations": [],
        },
        {
            "batch_id": "BAT-BETA-02", "batch_name": "grand-piano-a15-beta",
            "probe_id": "P-BETA", "rows": b_rows, "parameters": {"components": COMPONENTS},
            "old_attribution": {"wiring": list(W_B_OLD)},
            "signed_report": b_report,
            "late_computations": [
                {
                    "computation_id": "CALC-BETA-OLD-LATE", "run_id": "RUN-BETA-OLD-LATE",
                    "returned_late": True, "bound_wiring": list(W_B_OLD),
                    "variance_kept": b_report["variance_kept"],
                    "note": "按旧归属提交的 PCA 计算在冲突判定后才回结果。",
                }
            ],
        },
        {
            "batch_id": "BAT-GAMMA-03", "batch_name": "grand-piano-a15-gamma",
            "probe_id": "P-GAMMA", "rows": c_rows, "parameters": {"components": COMPONENTS},
            "old_attribution": {"wiring": list(W_C_OLD)},
            "signed_report": c_report, "late_computations": [],
        },
        {
            "batch_id": "BAT-DELTA-04", "batch_name": "grand-piano-a15-delta",
            "probe_id": "P-DELTA", "rows": d_rows, "parameters": {"components": COMPONENTS},
            "old_attribution": {"wiring": list(W_D_OLD)},
            "signed_report": None,
            "old_run": {
                "run_id": "RUN-DELTA-OLD", "state": "succeeded", "review": "rejected",
                "variance_kept": d_old_load["variance_kept"],
                "gate_passed": d_old_load["gate_passed"],
                "note": "旧归属计算解释方差未过 0.82 原门槛，审核拒绝。",
            },
            "late_computations": [],
        },
    ]

    return {
        "meta": {
            "case": CASE_NAME,
            "title": "换线探头频带归属与晚到对照冲突处置",
            "seed": SCENARIO_SEED,
            "threshold": THRESHOLD,
            "components": COMPONENTS,
            "tolerance": tolerance,
            "generated_for": "2026-12-02 早班交接",
            "timeline": [
                {"at": "2026-11-28T08:30+08:00", "event": "analyst 导入四个自有批次"},
                {"at": "2026-11-28T09:40+08:00", "event": "同次触键 on-time 对照入账，跨批对到 STD-GRAND-01，旧归属唯一"},
                {"at": "2026-11-30T16:40+08:00", "event": "A/B/C 三批报告审核签署并发布；D 批未过门槛被拒"},
                {"at": "2026-12-02T07:55+08:00", "event": "late 对照记录补录，接线路径冲突"},
                {"at": "2026-12-02T08:10+08:00", "event": "B 批旧归属计算晚回（RUN-BETA-OLD-LATE），按规则不计入恢复依据"},
                {"at": "2026-12-02T08:20+08:00", "event": "值班员运行最少舍弃接法枚举与批次处置回读"},
            ],
        },
        "standard_probe": {"probe_id": "STD-GRAND-01", "label": "标准探头（频带标签未换线）",
                          "bands": BANDS},
        "probes": [
            {"probe_id": "P-ALPHA", "batch_id": "BAT-ALPHA-01", "path_note": "1000/2000 对调"},
            {"probe_id": "P-BETA", "batch_id": "BAT-BETA-02", "path_note": "125/250 对调；晚到证据指向反序路径"},
            {"probe_id": "P-GAMMA", "batch_id": "BAT-GAMMA-03", "path_note": "循环换线；晚到证据平分两条路径"},
            {"probe_id": "P-DELTA", "batch_id": "BAT-DELTA-04", "path_note": "250/500 对调；批次本征结构弱"},
        ],
        "controls": controls,
        "batches": batches,
    }
