"""Probe cable re-wiring reconciliation for the piano band workflow.

A field probe whose cables were swapped prints the five canonical band names
(``band_125`` ... ``band_2000``) on the wrong physical channels.  A wiring is a
permutation ``w`` where ``w[j]`` is the canonical band index carried by the
probe channel that is labelled ``BANDS[j]``.

A *control record* is a same-keystroke comparison between one field probe and
the standard probe: both sides measured the same hammer strike, so their five
band energies must agree once the correct wiring is applied.  One control alone
can admit several pairings; aggregating controls across batches against the
single standard probe pins the wiring down.

When late controls make the evidence conflict, no wiring may satisfy every
record.  The exact solver enumerates all ``5! = 120`` wirings and returns
**every** wiring that discards the minimum number of controls (a discarded
control is one the wiring cannot explain within the matching tolerance).  The
batch policy then decides release / hold / recompute-and-gate using the
project's original handoff threshold (``variance_kept >= 0.82``); signed
reports are frozen on their original basis and late-returned computations
bound to an obsolete attribution never count.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from itertools import permutations
from typing import Any, Iterable, Sequence

from src.domain.algorithm import BANDS
from src.domain.decision import RULE

BAND_COUNT = len(BANDS)
ALL_WIRINGS: tuple[tuple[int, ...], ...] = tuple(permutations(range(BAND_COUNT)))
MATCH_TOLERANCE = 2.0
THRESHOLD = float(RULE["threshold"])  # 0.82, the original acceptance gate


class WiringError(ValueError):
    """Input records cannot be reconciled."""


# ---------------------------------------------------------------------------
# Permutation helpers
# ---------------------------------------------------------------------------

def check_wiring(w: Sequence[int]) -> tuple[int, ...]:
    w = tuple(int(v) for v in w)
    if len(w) != BAND_COUNT or sorted(w) != list(range(BAND_COUNT)):
        raise WiringError(f"Wiring must be a permutation of {BAND_COUNT} band indices, got {w!r}.")
    return w


def inverse(w: Sequence[int]) -> tuple[int, ...]:
    """``inv[k]`` = recorded channel index carrying canonical band ``k``."""
    w = check_wiring(w)
    inv = [0] * BAND_COUNT
    for recorded, canonical in enumerate(w):
        inv[canonical] = recorded
    return tuple(inv)


def wiring_mapping(w: Sequence[int]) -> dict[str, str]:
    """Human readable ``{recorded band label: true canonical band label}``."""
    w = check_wiring(w)
    return {BANDS[j]: BANDS[w[j]] for j in range(BAND_COUNT)}


def mapping_to_wiring(mapping: dict[str, str]) -> tuple[int, ...]:
    try:
        return tuple(BANDS.index(mapping[recorded]) for recorded in BANDS)
    except (KeyError, ValueError) as error:
        raise WiringError(f"Invalid band mapping: {mapping!r}") from error


def wiring_code(w: Sequence[int]) -> str:
    """Compact stable code such as ``W-0-1-2-4-3``."""
    return "W-" + "-".join(str(int(v)) for v in check_wiring(w))


def relabel_rows(rows: Sequence[dict[str, Any]], w: Sequence[int], *, id_field: str = "id") -> list[dict[str, Any]]:
    """Re-tag recorded-label rows into canonical band order under wiring ``w``.

    The returned rows carry the canonical ``BANDS`` keys with the energy that
    the correctly aligned compression pipeline expects.
    """
    w = check_wiring(w)
    inv = inverse(w)
    relabelled: list[dict[str, Any]] = []
    for row in rows:
        canonical = {id_field: row[id_field]} if id_field in row else {}
        recorded_values = [float(row[band]) for band in BANDS]
        for canonical_index, recorded_index in enumerate(inv):
            canonical[BANDS[canonical_index]] = recorded_values[recorded_index]
        relabelled.append(canonical)
    return relabelled


def basis_digest(*parts: Any) -> str:
    """Stable SHA-256 over the immutable basis pieces of a decision."""
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), allow_nan=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Control records and alignment scoring
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Control:
    control_id: str
    event_id: str
    probe_id: str
    recorded: tuple[float, ...]   # probe channels in BANDS (recorded label) order
    standard: tuple[float, ...]    # standard probe in canonical BANDS order
    wave: str = "on_time"         # 'on_time' | 'late'
    arrived_seq: int = 0

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Control":
        try:
            recorded = tuple(float(v) for v in raw["recorded"])
            standard = tuple(float(v) for v in raw["standard"])
        except (KeyError, TypeError, ValueError) as error:
            raise WiringError(f"Control {raw.get('control_id')!r} needs numeric recorded/standard vectors.") from error
        if len(recorded) != BAND_COUNT or len(standard) != BAND_COUNT:
            raise WiringError(
                f"Control {raw.get('control_id')!r} must carry {BAND_COUNT} values per side."
            )
        wave = raw.get("wave", "on_time")
        if wave not in ("on_time", "late"):
            raise WiringError(f"Control {raw.get('control_id')!r} has unknown wave {wave!r}.")
        return cls(
            control_id=str(raw["control_id"]),
            event_id=str(raw["event_id"]),
            probe_id=str(raw["probe_id"]),
            recorded=recorded,
            standard=standard,
            wave=wave,
            arrived_seq=int(raw.get("arrived_seq", 0) or 0),
        )

    def aligned(self, w: Sequence[int]) -> tuple[float, ...]:
        """Probe vector moved into canonical band order for wiring ``w``."""
        inv = inverse(w)
        return tuple(self.recorded[j] for j in inv)


def alignment_cost(control: Control | dict[str, Any], w: Sequence[int]) -> float:
    """Root-mean-square energy mismatch (0-100 scale) after applying ``w``."""
    c = control if isinstance(control, Control) else Control.from_dict(control)
    aligned = c.aligned(w)
    total = sum((a - s) ** 2 for a, s in zip(aligned, c.standard))
    return math.sqrt(total / BAND_COUNT)


def candidate_wirings(control: Control | dict[str, Any], tolerance: float = MATCH_TOLERANCE) -> list[dict[str, Any]]:
    """All plausible pairings for one same-keystroke control, ranked by cost."""
    c = control if isinstance(control, Control) else Control.from_dict(control)
    ranked = sorted(
        ({"wiring": list(w), "code": wiring_code(w), "mapping": wiring_mapping(w),
          "cost": round(alignment_cost(c, w), 6)}
         for w in ALL_WIRINGS),
        key=lambda item: (item["cost"], item["code"]),
    )
    best_cost = ranked[0]["cost"]
    plausible = [item for item in ranked if item["cost"] <= max(tolerance, best_cost + 1.0)]
    for item in plausible:
        item["consistent"] = item["cost"] <= tolerance
    return plausible


# ---------------------------------------------------------------------------
# Exact minimum-discard reconciliation
# ---------------------------------------------------------------------------

@dataclass
class WiringEvaluation:
    wiring: tuple[int, ...]
    satisfied: list[str] = field(default_factory=list)
    discarded: list[str] = field(default_factory=list)
    costs: dict[str, float] = field(default_factory=dict)

    @property
    def discard_count(self) -> int:
        return len(self.discarded)

    @property
    def retained_cost(self) -> float:
        return round(sum(self.costs[cid] for cid in self.satisfied), 6)

    def to_dict(self, *, control_index: dict[str, Control] | None = None) -> dict[str, Any]:
        return {
            "wiring": list(self.wiring),
            "code": wiring_code(self.wiring),
            "mapping": wiring_mapping(self.wiring),
            "discard_count": self.discard_count,
            "retained_control_count": len(self.satisfied),
            "retained_cost": self.retained_cost,
            "satisfied_controls": list(self.satisfied),
            "discarded_controls": list(self.discarded),
            "discarded_waves": sorted({control_index[cid].wave for cid in self.discarded}
                                      if control_index else []),
        }


def evaluate_wiring(controls: Sequence[Control], w: Sequence[int], tolerance: float) -> WiringEvaluation:
    w = check_wiring(w)
    evaluation = WiringEvaluation(wiring=w)
    for control in controls:
        cost = alignment_cost(control, w)
        evaluation.costs[control.control_id] = round(cost, 6)
        if cost <= tolerance:
            evaluation.satisfied.append(control.control_id)
        else:
            evaluation.discarded.append(control.control_id)
    evaluation.satisfied.sort()
    evaluation.discarded.sort()
    return evaluation


def reconcile(controls: Iterable[Control | dict[str, Any]],
              tolerance: float = MATCH_TOLERANCE) -> dict[str, Any]:
    """Enumerate every wiring and return all minimum-discard optima.

    The result is exact: there are only ``5!`` permutations, so each one is
    scored against every control.  ``optimal_wirings`` contains *all* wirings
    attaining ``min_discard`` (ordered by retained alignment cost and code),
    never a single guessed answer.
    """
    cs = [c if isinstance(c, Control) else Control.from_dict(c) for c in controls]
    if not cs:
        raise WiringError("Reconciliation requires at least one control record.")
    if len({c.control_id for c in cs}) != len(cs):
        raise WiringError("Control ids must be unique within a reconciliation.")
    index = {c.control_id: c for c in cs}

    evaluations = [evaluate_wiring(cs, w, tolerance) for w in ALL_WIRINGS]
    min_discard = min(e.discard_count for e in evaluations)
    optimal = [e for e in evaluations if e.discard_count == min_discard]
    optimal.sort(key=lambda e: (e.retained_cost, wiring_code(e.wiring)))
    ranking = sorted(
        evaluations,
        key=lambda e: (e.discard_count, e.retained_cost, wiring_code(e.wiring)),
    )
    return {
        "tolerance": tolerance,
        "control_count": len(cs),
        "min_discard": min_discard,
        "optimal_count": len(optimal),
        "unique": len(optimal) == 1,
        "confirmed_wiring": list(optimal[0].wiring) if len(optimal) == 1 else None,
        "optimal_wirings": [e.to_dict(control_index=index) for e in optimal],
        "ranking": [e.to_dict(control_index=index) for e in ranking],
        "control_candidates": {
            c.control_id: candidate_wirings(c, tolerance) for c in cs
        },
    }


def attribute_early(early_controls: Sequence[Control | dict[str, Any]],
                    tolerance: float = MATCH_TOLERANCE) -> dict[str, Any]:
    """Derive the historical attribution from on-time controls only.

    The old attribution is accepted only when the early evidence has a unique
    minimum-discard wiring that explains every early control.  The continuous
    best-fit permutation must agree, guarding against tolerance artefacts.
    """
    result = reconcile(early_controls, tolerance)
    cs = [c if isinstance(c, Control) else Control.from_dict(c) for c in early_controls]
    best_fit = min(
        ALL_WIRINGS,
        key=lambda w: (sum(alignment_cost(c, w) for c in cs), wiring_code(w)),
    )
    unique_full = result["unique"] and result["min_discard"] == 0
    agreed = unique_full and tuple(result["confirmed_wiring"]) == best_fit
    return {
        "wiring": list(result["confirmed_wiring"]) if unique_full else list(best_fit),
        "code": wiring_code(best_fit),
        "mapping": wiring_mapping(best_fit),
        "unique": bool(agreed),
        "min_discard": result["min_discard"],
        "best_fit_code": wiring_code(best_fit),
        "optimal_count": result["optimal_count"],
        "tolerance": tolerance,
    }


# ---------------------------------------------------------------------------
# Compression load under a confirmed attribution
# ---------------------------------------------------------------------------

def compression_load(rows: Sequence[dict[str, Any]], w: Sequence[int],
                     parameters: dict[str, Any] | None = None,
                     threshold: float = THRESHOLD) -> dict[str, Any]:
    """Run the project PCA compression on correctly relabelled batch rows.

    Returns the real ``algorithm.evaluate`` report with band loadings attached
    to canonical band names and the original 0.82 gate verdict.
    """
    from src.domain.algorithm import evaluate
    from src.domain.contract import Parameters as ParametersSchema

    params = ParametersSchema.model_validate(parameters or {"components": 2})
    canonical_rows = relabel_rows(rows, w)
    result = evaluate(canonical_rows, params)
    variance = float(result["metrics"]["variance_kept"])
    return {
        "wiring": list(check_wiring(w)),
        "code": wiring_code(w),
        "mapping": wiring_mapping(w),
        "components": params.components,
        "variance_kept": round(variance, 6),
        "threshold": threshold,
        "gate_passed": variance >= threshold,
        "gate_rule": RULE,
        "loadings": [
            {"component": axis_index + 1,
             "loadings": {BANDS[j]: float(axis[j]) for j in range(BAND_COUNT)}}
            for axis_index, axis in enumerate(result["diagnostics"]["loadings"])
        ],
        "means": {BANDS[j]: float(result["diagnostics"]["means"][j]) for j in range(BAND_COUNT)},
        "scales": {BANDS[j]: float(result["diagnostics"]["scales"][j]) for j in range(BAND_COUNT)},
        "median_error": result["metrics"]["median_error"],
        "review_ids": [record["id"] for record in result["records"] if record["review"]],
        "record_count": len(result["records"]),
    }


# ---------------------------------------------------------------------------
# Batch governance: release / hold / recompute / resume
# ---------------------------------------------------------------------------

STATE_CONTINUE = "continue_release"        # old attribution still uniquely valid -> keep shipping
STATE_RESUMED = "resumed"                  # new unique attribution + fresh recompute passes gate
STATE_HELD_AMBIGUOUS = "held_ambiguous"    # several minimum-discard wirings -> no unique attribution
STATE_HELD_CONFLICT = "held_conflict"      # new unique attribution but recompute below gate
REASON_OLD_HELD = "old_attribution_still_unique"
REASON_AMBIGUOUS = "multiple_minimum_discard_wirings"
REASON_OVERTURNED_GATE = "new_attribution_below_threshold"
REASON_CONFLICT = "late_controls_conflict"


def _control_ids_for_probe(controls: Sequence[Control], probe_id: str) -> list[str]:
    return sorted(c.control_id for c in controls if c.probe_id == probe_id)


def assess_batch(batch: dict[str, Any], controls: Sequence[Control | dict[str, Any]],
                 tolerance: float = MATCH_TOLERANCE,
                 threshold: float = THRESHOLD) -> dict[str, Any]:
    """Apply the shift policy to one batch.

    ``batch`` keys: ``batch_id``, ``batch_name``, ``probe_id``,
    ``old_attribution`` (``{"wiring": [...]}``), optional ``rows`` (recorded
    label observations for recompute), ``parameters``, ``signed_report``
    (frozen original basis or None), ``late_computations`` (results that
    returned late, each with ``bound_wiring``).
    """
    cs = [c if isinstance(c, Control) else Control.from_dict(c) for c in controls]
    probe_id = str(batch["probe_id"])
    probe_controls = [c for c in cs if c.probe_id == probe_id]
    if not probe_controls:
        raise WiringError(f"Batch {batch.get('batch_id')} has no controls for probe {probe_id}.")

    old_w = check_wiring(batch["old_attribution"]["wiring"])
    reconciliation = reconcile(probe_controls, tolerance)
    optimal = reconciliation["optimal_wirings"]
    optimal_perms = [tuple(item["wiring"]) for item in optimal]
    late_ids = sorted(c.control_id for c in probe_controls if c.wave == "late")

    signed = batch.get("signed_report")
    stale_inputs = batch.get("late_computations") or []

    decision: dict[str, Any] = {
        "batch_id": batch["batch_id"],
        "batch_name": batch.get("batch_name", batch["batch_id"]),
        "probe_id": probe_id,
        "old_attribution": {
            "wiring": list(old_w), "code": wiring_code(old_w), "mapping": wiring_mapping(old_w),
        },
        "reconciliation": {
            "control_count": reconciliation["control_count"],
            "min_discard": reconciliation["min_discard"],
            "optimal_count": reconciliation["optimal_count"],
            "unique": reconciliation["unique"],
            "confirmed_wiring": reconciliation["confirmed_wiring"],
            "optimal_wirings": optimal,
        },
        "late_control_ids": late_ids,
        "frozen_signed_report": signed,
        "basis_preserved": bool(signed),
        "stale_computations": [],
        "stop_reasons": [],
        "involved_control_ids": [],
        "state": None,
        "reason_code": None,
        "confirmed_wiring": None,
        "recompute": None,
        "release_allowed": False,
    }

    # Controls in the conflict footprint: every late record plus every control
    # discarded by any of the minimum-discard wirings.
    involved = set(late_ids)
    for item in optimal:
        involved.update(item["discarded_controls"])
    decision["involved_control_ids"] = sorted(involved)

    # Late-returned old computations are adjudicated before any recovery.  A
    # computation is counted only if it is a fresh recompute under the newly
    # confirmed attribution performed by this assessment; anything bound to
    # the obsolete path is recorded and ignored.
    confirmed_new: tuple[int, ...] | None = (
        tuple(reconciliation["confirmed_wiring"]) if reconciliation["unique"] else None
    )
    for stale in stale_inputs:
        bound = check_wiring(stale["bound_wiring"])
        is_current = confirmed_new is not None and bound == confirmed_new
        decision["stale_computations"].append({
            "computation_id": stale.get("computation_id"),
            "run_id": stale.get("run_id"),
            "returned_late": bool(stale.get("returned_late", True)),
            "bound_wiring": list(bound),
            "bound_code": wiring_code(bound),
            "variance_kept": stale.get("variance_kept"),
            "ignored": not is_current,
            "ignore_reason": None if is_current else "late_returned_old_computation_not_counted",
        })

    old_is_unique_optimum = reconciliation["unique"] and confirmed_new == old_w

    if old_is_unique_optimum:
        # The old attribution survives the late evidence unchanged and uniquely.
        decision["state"] = STATE_CONTINUE
        decision["reason_code"] = REASON_OLD_HELD
        decision["release_allowed"] = True
        decision["confirmed_wiring"] = list(old_w)
        decision["stop_reasons"] = []
        if signed is None and batch.get("rows"):
            decision["recompute"] = compression_load(
                batch["rows"], old_w, batch.get("parameters"), threshold)
        return decision

    # The old attribution no longer holds uniquely: the batch is stopped.
    decision["release_allowed"] = False
    decision["stop_reasons"].append({
        "code": REASON_CONFLICT,
        "detail": (
            f"Late controls ({len(late_ids)} records: {', '.join(late_ids) or 'none'}) "
            f"make the wiring path conflict; minimum discard is "
            f"{reconciliation['min_discard']} across {reconciliation['optimal_count']} "
            "optimal wiring(s)."
        ),
        "late_control_ids": late_ids,
    })

    if reconciliation["optimal_count"] > 1:
        decision["state"] = STATE_HELD_AMBIGUOUS
        decision["reason_code"] = REASON_AMBIGUOUS
        decision["stop_reasons"].append({
            "code": REASON_AMBIGUOUS,
            "detail": (
                f"{reconciliation['optimal_count']} wirings all discard exactly "
                f"{reconciliation['min_discard']} controls; attribution is not unique, "
                "so no single compression basis is confirmed."
            ),
            "optimal_codes": [item["code"] for item in optimal],
        })
        return decision

    # Unique new attribution -> invalidate the old basis and recompute under it.
    assert confirmed_new is not None
    decision["confirmed_wiring"] = list(confirmed_new)
    if not batch.get("rows"):
        raise WiringError(
            f"Batch {batch['batch_id']} needs observation rows to recompute under {wiring_code(confirmed_new)}."
        )
    load = compression_load(batch["rows"], confirmed_new, batch.get("parameters"), threshold)
    decision["recompute"] = load
    if load["gate_passed"]:
        decision["state"] = STATE_RESUMED
        decision["reason_code"] = "new_attribution_gate_passed"
        decision["release_allowed"] = True
        decision["stop_reasons"] = [r for r in decision["stop_reasons"] if r["code"] != REASON_CONFLICT]
        # The conflict still explains the invalidation history, but the batch is
        # no longer stopped; keep an invalidation record for the audit trail.
        decision["invalidation"] = {
            "old_code": wiring_code(old_w),
            "new_code": wiring_code(confirmed_new),
            "gate": {"metric": "variance_kept", "observed": load["variance_kept"],
                     "threshold": threshold, "passed": True},
        }
    else:
        decision["state"] = STATE_HELD_CONFLICT
        decision["reason_code"] = REASON_OVERTURNED_GATE
        decision["stop_reasons"].append({
            "code": REASON_OVERTURNED_GATE,
            "detail": (
                f"Recomputed under new attribution {wiring_code(confirmed_new)}: "
                f"variance_kept={load['variance_kept']} < original threshold {threshold}; "
                "handoff does not resume."
            ),
            "gate": {"metric": "variance_kept", "observed": load["variance_kept"],
                     "threshold": threshold, "passed": False},
        })
    return decision


def run_incident(scenario: dict[str, Any], tolerance: float = MATCH_TOLERANCE,
                 threshold: float = THRESHOLD) -> dict[str, Any]:
    """Reconcile every probe in a scenario and produce the shift readback."""
    controls = [Control.from_dict(raw) for raw in scenario["controls"]]
    decisions = [assess_batch(batch, controls, tolerance=tolerance, threshold=threshold)
                 for batch in scenario["batches"]]

    stopped = [d for d in decisions if not d["release_allowed"]]
    continuing = [d for d in decisions if d["state"] == STATE_CONTINUE]
    resumed = [d for d in decisions if d["state"] == STATE_RESUMED]
    ignored_stale = [
        {"batch_id": d["batch_id"], **item}
        for d in decisions for item in d["stale_computations"] if item["ignored"]
    ]
    frozen = [
        {"batch_id": d["batch_id"], "report_id": d["frozen_signed_report"].get("report_id"),
         "run_id": d["frozen_signed_report"].get("run_id"),
         "verdict": d["frozen_signed_report"].get("verdict"),
         "basis_code": d["old_attribution"]["code"],
         "variance_kept": d["frozen_signed_report"].get("variance_kept"),
         "sha256": d["frozen_signed_report"].get("dataset_sha256")}
        for d in decisions if d.get("frozen_signed_report")
    ]
    return {
        "case": scenario.get("meta", {}),
        "standard_probe": scenario.get("standard_probe"),
        "threshold": threshold,
        "tolerance": tolerance,
        "summary": {
            "batch_total": len(decisions),
            "continuing": len(continuing),
            "resumed": len(resumed),
            "stopped": len(stopped),
            "frozen_signed_reports": len(frozen),
            "ignored_stale_computations": len(ignored_stale),
            "control_total": len(controls),
            "late_control_total": sum(1 for c in controls if c.wave == "late"),
        },
        "decisions": decisions,
        "stopped_batches": [
            {"batch_id": d["batch_id"], "batch_name": d["batch_name"], "probe_id": d["probe_id"],
             "state": d["state"], "reason_code": d["reason_code"],
             "stop_reasons": d["stop_reasons"], "involved_control_ids": d["involved_control_ids"],
             "optimal_wirings": d["reconciliation"]["optimal_wirings"]}
            for d in stopped
        ],
        "continuing_batches": [
            {"batch_id": d["batch_id"], "probe_id": d["probe_id"],
             "old_code": d["old_attribution"]["code"], "involved_control_ids": d["involved_control_ids"]}
            for d in continuing
        ],
        "resumed_batches": [
            {"batch_id": d["batch_id"], "probe_id": d["probe_id"],
             "old_code": d["old_attribution"]["code"],
             "new_code": d["confirmed_wiring"] and wiring_code(d["confirmed_wiring"]),
             "variance_kept": d["recompute"]["variance_kept"],
             "involved_control_ids": d["involved_control_ids"]}
            for d in resumed
        ],
        "frozen_signed_reports": frozen,
        "ignored_stale_computations": ignored_stale,
    }
