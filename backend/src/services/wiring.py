from uuid import UUID

from src.database import pool
from src.domain.wiring import WiringError, run_incident
from src.errors import Problem
from src.models import audit, datasets as datasets_model, wiring as wiring_model
from src.schemas.wiring import AssessInput, CaseCreate, ControlBatchInput


def _case_or_404(conn, case_id: UUID):
    case = wiring_model.retrieve_case(conn, case_id)
    if case is None:
        raise Problem(404, "wiring_case_missing", "Wiring reconciliation case was not found.")
    return case


def create_case(data: CaseCreate, actor_id):
    with pool.connection() as conn:
        case = wiring_model.create_case(conn, data.name, data.threshold, data.tolerance, actor_id)
        if case is None:
            raise Problem(409, "wiring_case_name_conflict",
                          f"A wiring case named {data.name!r} already exists.")
        audit.record(conn, actor_id, "wiring.case_created", case["id"],
                     {"name": data.name, "threshold": data.threshold, "tolerance": data.tolerance})
    return case


def list_cases(limit: int, offset: int):
    with pool.connection() as conn:
        return wiring_model.list_cases(conn, limit, offset)


def case_detail(case_id: UUID):
    with pool.connection() as conn:
        case = _case_or_404(conn, case_id)
        control_count = wiring_model.count_controls(conn, case_id)
        decisions = wiring_model.list_decisions(conn, case_id)
    return {**case, "control_count": control_count,
            "decision_count": len(decisions), "decisions": decisions}


def add_controls(case_id: UUID, data: ControlBatchInput, actor_id):
    controls = [item.model_dump() for item in data.controls]
    try:
        # Validate every record through the domain parser before writing.
        from src.domain.wiring import Control
        for raw in controls:
            Control.from_dict(raw)
    except WiringError as error:
        raise Problem(422, "invalid_control", str(error)) from None
    with pool.connection() as conn:
        case = _case_or_404(conn, case_id)
        if case["status"] == "decided":
            raise Problem(409, "case_decided",
                          "The case already has a decision snapshot; create a new case for new arrivals.")
        for raw in controls:
            wiring_model.upsert_control(conn, case_id, raw)
        total = wiring_model.count_controls(conn, case_id)
        audit.record(conn, actor_id, "wiring.controls_ingested", case_id,
                     {"received": len(controls), "total": total})
    return {"case_id": str(case_id), "received": len(controls), "control_count": total}


def list_controls(case_id: UUID, limit: int, offset: int):
    with pool.connection() as conn:
        _case_or_404(conn, case_id)
        return wiring_model.list_controls(conn, case_id, limit, offset)


def _batch_payload(batch) -> dict:
    payload = {
        "batch_id": batch.batch_id,
        "batch_name": batch.batch_name,
        "probe_id": batch.probe_id,
        "old_attribution": {"wiring": list(batch.old_wiring)},
        "parameters": {"components": batch.components},
        "signed_report": batch.signed_report.model_dump() if batch.signed_report else None,
        "late_computations": [item.model_dump() for item in batch.late_computations],
    }
    if batch.rows is not None:
        payload["rows"] = [row.model_dump() for row in batch.rows]
    elif batch.dataset_id is not None:
        with pool.connection() as conn:
            dataset = datasets_model.retrieve(conn, batch.dataset_id)
        if dataset is None:
            raise Problem(404, "dataset_missing", f"Dataset {batch.dataset_id} was not found.")
        payload["rows"] = dataset["rows"]
    return payload


def assess(case_id: UUID, data: AssessInput, actor_id):
    with pool.connection() as conn:
        case = _case_or_404(conn, case_id)
        control_rows = wiring_model.list_controls(conn, case_id, limit=100000, offset=0)
        if not control_rows:
            raise Problem(409, "no_controls", "Ingest same-keystroke controls before assessing a case.")
        controls = [row["payload"] for row in control_rows]
        batches = [_batch_payload(batch) for batch in data.batches]
        scenario = {
            "meta": {"case": case["name"]},
            "controls": controls,
            "batches": batches,
        }
        try:
            report = run_incident(
                scenario,
                tolerance=float(case["tolerance"]),
                threshold=float(case["threshold"]),
            )
        except WiringError as error:
            raise Problem(422, "wiring_reconciliation_failed", str(error)) from None
        wiring_model.replace_decisions(conn, case_id, report["decisions"])
        wiring_model.save_report(conn, case_id, report)
        stopped = [d["batch_id"] for d in report["decisions"] if not d["release_allowed"]]
        audit.record(conn, actor_id, "wiring.assessed", case_id,
                     {"batches": len(report["decisions"]), "stopped": stopped,
                      "min_discards": {d["batch_id"]: d["reconciliation"]["min_discard"]
                                       for d in report["decisions"]}})
    return report


def readback(case_id: UUID):
    with pool.connection() as conn:
        case = _case_or_404(conn, case_id)
        if case["report"] is None:
            raise Problem(409, "case_not_decided", "Run assessment before reading the shift readback.")
        return case["report"]
