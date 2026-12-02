"""Tests for the probe-wiring reconciliation domain engine (no database)."""
import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.domain.algorithm import BANDS
from src.domain.wiring import (
    ALL_WIRINGS,
    MATCH_TOLERANCE,
    Control,
    alignment_cost,
    assess_batch,
    attribute_early,
    candidate_wirings,
    compression_load,
    inverse,
    mapping_to_wiring,
    reconcile,
    relabel_rows,
    run_incident,
    wiring_code,
    wiring_mapping,
)
from src.domain.wiring_scenario import (
    SCENARIO_SEED,
    W_B_NEW,
    W_B_OLD,
    W_C_NEW_1,
    W_C_NEW_2,
    W_C_OLD,
    W_D_NEW,
    W_D_OLD,
    W_A_OLD,
    build_scenario,
)


def _control(cid, w, event_vector=None, probe="P1", wave="on_time", noise=0.0):
    import numpy as np
    rng = np.random.default_rng(abs(hash(cid)) % (2**32))
    s = np.asarray(event_vector if event_vector is not None else [56, 44, 37, 29, 21], dtype=float)
    recorded = s[list(w)] + rng.normal(0, noise, 5)
    return Control(cid, f"KEV-{cid}", probe, tuple(round(float(v), 3) for v in recorded),
                   tuple(round(float(v), 3) for v in s), wave=wave)


def test_all_wirings_are_120_distinct_permutations():
    assert len(ALL_WIRINGS) == 120
    assert len(set(ALL_WIRINGS)) == 120
    for w in ALL_WIRINGS:
        assert sorted(w) == list(range(5))
        assert inverse(inverse(w)) == w


def test_mapping_round_trip():
    for w in ALL_WIRINGS[:20]:
        assert mapping_to_wiring(wiring_mapping(w)) == w


def test_relabel_recovers_canonical_order():
    w = (3, 0, 4, 1, 2)
    canonical = [{"id": "r1", **{b: float(i + 1) for i, b in enumerate(BANDS)}}]
    # Build crossed recorded rows: recorded channel j carries canonical band w[j].
    crossed = [{"id": "r1", **{BANDS[j]: canonical[0][BANDS[w[j]]] for j in range(5)}}]
    restored = relabel_rows(crossed, w)
    for b in BANDS:
        assert restored[0][b] == canonical[0][b]


def test_correct_wiring_has_lowest_cost():
    w = (2, 0, 4, 1, 3)
    c = _control("C1", w, noise=0.0)
    costs = sorted((alignment_cost(c, other), other) for other in ALL_WIRINGS)
    assert costs[0][1] == w
    assert alignment_cost(c, w) < 1e-9


def test_reconcile_unique_optimum_with_zero_discard():
    w = W_A_OLD
    controls = [_control(f"E{i}", w, noise=0.2) for i in range(6)]
    rec = reconcile(controls, tolerance=2.0)
    assert rec["min_discard"] == 0
    assert rec["optimal_count"] == 1
    assert tuple(rec["confirmed_wiring"]) == w
    assert rec["optimal_wirings"][0]["discarded_controls"] == []


def test_reconcile_returns_all_tied_minimum_discard_wirings():
    # Two balanced evidence groups force an exact tie between two wirings.
    w1, w2 = W_C_NEW_1, W_C_NEW_2
    controls = [_control(f"A{i}", w1, noise=0.1) for i in range(4)]
    controls += [_control(f"B{i}", w2, noise=0.1) for i in range(4)]
    rec = reconcile(controls, tolerance=2.0)
    codes = {o["code"] for o in rec["optimal_wirings"]}
    assert codes == {wiring_code(w1), wiring_code(w2)}
    assert all(o["discard_count"] == rec["min_discard"] for o in rec["optimal_wirings"])
    assert rec["min_discard"] == 4  # each optimum keeps its own 4, discards the other group


def test_solver_matches_independent_exhaustive_scan():
    # Property test: the reported optimum set equals a naive independent scan.
    controls = [_control(f"X{i}", w, noise=0.3)
                for i, w in enumerate([W_A_OLD, W_B_OLD, W_C_OLD, W_D_OLD, W_B_NEW, W_C_NEW_1])]
    tol = 2.0
    naive = []
    for w in ALL_WIRINGS:
        discarded = [c.control_id for c in controls if alignment_cost(c, w) > tol]
        naive.append((len(discarded), w, sorted(discarded)))
    minimum = min(n for n, _, _ in naive)
    expected = {w for n, w, _ in naive if n == minimum}
    rec = reconcile(controls, tolerance=tol)
    got = {tuple(o["wiring"]) for o in rec["optimal_wirings"]}
    assert got == expected
    assert rec["min_discard"] == minimum


def test_candidate_wirings_include_evidence():
    c = _control("C1", W_D_NEW, noise=0.2)
    candidates = candidate_wirings(c, tolerance=2.0)
    assert any(item["code"] == wiring_code(W_D_NEW) for item in candidates)
    assert candidates[0]["code"] == wiring_code(W_D_NEW)


def test_attribute_early_requires_unique():
    early = [_control(f"E{i}", W_B_OLD, noise=0.2) for i in range(5)]
    attr = attribute_early(early)
    assert attr["unique"] is True
    assert tuple(attr["wiring"]) == W_B_OLD


def test_compression_load_runs_real_pca_and_gate():
    import numpy as np
    rng = np.random.default_rng(7)
    rows = []
    for i in range(60):
        latent = rng.normal(size=2)
        vals = np.clip([40 + 15 * latent[0] + 8 * latent[1] + rng.normal(0, 0.5) for _ in range(5)], 0, 100)
        rows.append({"id": f"r{i:03d}", **{b: float(v) for b, v in zip(BANDS, vals)}})
    load = compression_load(rows, W_A_OLD, {"components": 2})
    assert 0.0 <= load["variance_kept"] <= 1.0
    assert load["threshold"] == 0.82
    assert len(load["loadings"]) == 2
    assert set(load["loadings"][0]["loadings"]) == set(BANDS)


def test_variance_invariant_to_permutation():
    """PCA explained variance is a column-permutation invariant; only the
    band-named loadings move.  This pins the honest gate semantics."""
    import numpy as np
    rng = np.random.default_rng(99)
    rows = [{"id": f"r{i:03d}", **{b: float(v) for b, v in zip(BANDS, rng.normal(40, 12, 5))}}
            for i in range(120)]
    l1 = compression_load(rows, W_A_OLD, {"components": 2})
    l2 = compression_load(rows, W_B_NEW, {"components": 2})
    assert abs(l1["variance_kept"] - l2["variance_kept"]) < 1e-9


def test_canonical_scenario_branch_outcomes():
    scn = build_scenario()
    assert scn["meta"]["seed"] == SCENARIO_SEED
    out = run_incident(scn)
    assert out["summary"] == {
        "batch_total": 4, "continuing": 1, "resumed": 1, "stopped": 2,
        "frozen_signed_reports": 3, "ignored_stale_computations": 1,
        "control_total": 41, "late_control_total": 23,
    }
    by_id = {d["batch_id"]: d for d in out["decisions"]}

    alpha = by_id["BAT-ALPHA-01"]
    assert alpha["state"] == "continue_release" and alpha["release_allowed"]
    assert alpha["confirmed_wiring"] == list(W_A_OLD)

    beta = by_id["BAT-BETA-02"]
    assert beta["state"] == "resumed" and beta["release_allowed"]
    assert beta["confirmed_wiring"] == list(W_B_NEW)
    assert beta["recompute"]["gate_passed"] is True
    assert beta["recompute"]["variance_kept"] >= 0.82
    assert beta["frozen_signed_report"]["attribution_code"] == wiring_code(W_B_OLD)
    stale = beta["stale_computations"][0]
    assert stale["ignored"] is True
    assert stale["ignore_reason"] == "late_returned_old_computation_not_counted"
    # The four on-time Beta controls are exactly the minimum-discard set.
    opt = beta["reconciliation"]["optimal_wirings"][0]
    assert opt["discarded_controls"] == ["CTL-B-ON01", "CTL-B-ON02", "CTL-B-ON03", "CTL-B-ON04"]

    gamma = by_id["BAT-GAMMA-03"]
    assert gamma["state"] == "held_ambiguous" and not gamma["release_allowed"]
    assert gamma["reason_code"] == "multiple_minimum_discard_wirings"
    assert {o["code"] for o in gamma["reconciliation"]["optimal_wirings"]} == {
        wiring_code(W_C_NEW_1), wiring_code(W_C_NEW_2)}
    assert gamma["frozen_signed_report"]["attribution_code"] == wiring_code(W_C_OLD)
    # Readback footprint covers all late records and the old on-time records.
    assert set(gamma["involved_control_ids"]) == {
        "CTL-C-ON01", "CTL-C-ON02", "CTL-C-ON03",
        *[f"CTL-C1-LA0{i}" for i in range(1, 5)],
        *[f"CTL-C2-LA0{i}" for i in range(1, 5)],
    }

    delta = by_id["BAT-DELTA-04"]
    assert delta["state"] == "held_conflict" and not delta["release_allowed"]
    assert delta["reason_code"] == "new_attribution_below_threshold"
    assert delta["confirmed_wiring"] == list(W_D_NEW)
    assert delta["recompute"]["gate_passed"] is False
    assert delta["recompute"]["variance_kept"] < 0.82
    assert delta["frozen_signed_report"] is None

    stopped_ids = {b["batch_id"] for b in out["stopped_batches"]}
    assert stopped_ids == {"BAT-GAMMA-03", "BAT-DELTA-04"}
    assert {b["batch_id"] for b in out["continuing_batches"]} == {"BAT-ALPHA-01"}
    assert {b["batch_id"] for b in out["resumed_batches"]} == {"BAT-BETA-02"}


def test_assess_rejects_unknown_probe_controls():
    with pytest.raises(Exception):
        assess_batch({"batch_id": "X", "probe_id": "NOPE",
                      "old_attribution": {"wiring": list(W_A_OLD)}},
                     [_control("C1", W_A_OLD, probe="P1")])
