"""Load the canonical probe-wiring incident into PostgreSQL through the service.

Idempotent by case name: a freshly seeded case is created, its 41 controls
ingested and the four batch decisions assessed.  Re-running against an
already decided case is a no-op.

Run from ``backend/``::

    python -m scripts.seed_wiring_case
"""
from __future__ import annotations

import json

from src.config import settings
from src.database import pool
from src.domain.wiring_scenario import CASE_NAME, build_scenario
from src.errors import Problem
from src.models import users
from src.schemas.wiring import (
    AssessInput,
    BatchAssessmentInput,
    CaseCreate,
    ControlBatchInput,
    ControlInput,
    LateComputationInput,
    SignedReportInput,
)
from src.services import wiring as wiring_service


def _analyst_id(conn):
    analyst = users.by_username(conn, "analyst")
    if analyst is None:
        raise RuntimeError("Run scripts.seed_demo first to create the analyst account.")
    return analyst["id"]


def seed_wiring_case() -> dict:
    scenario = build_scenario()
    with pool.connection() as conn:
        actor_id = _analyst_id(conn)

    try:
        case = wiring_service.create_case(
            CaseCreate(name=CASE_NAME, threshold=scenario["meta"]["threshold"],
                       tolerance=scenario["meta"]["tolerance"]),
            actor_id,
        )
        case_id = case["id"]
        created = True
    except Problem as error:
        if error.code != "wiring_case_name_conflict":
            raise
        with pool.connection() as conn:
            existing = wiring_service.wiring_model.retrieve_by_name(conn, CASE_NAME)
        if existing is None:  # pragma: no cover - defensive
            raise
        if existing["status"] == "decided":
            return {"case_id": str(existing["id"]), "status": "decided", "skipped": True}
        case_id = existing["id"]
        created = False

    controls = ControlBatchInput(controls=[ControlInput(**raw) for raw in scenario["controls"]])
    wiring_service.add_controls(case_id, controls, actor_id)

    batches = []
    for batch in scenario["batches"]:
        late = [
            LateComputationInput(**{k: item[k] for k in
                                    ("computation_id", "run_id", "bound_wiring",
                                     "variance_kept", "returned_late")})
            for item in batch["late_computations"]
        ]
        signed = SignedReportInput(**batch["signed_report"]) if batch["signed_report"] else None
        batches.append(BatchAssessmentInput(
            batch_id=batch["batch_id"],
            batch_name=batch["batch_name"],
            probe_id=batch["probe_id"],
            old_wiring=batch["old_attribution"]["wiring"],
            components=batch["parameters"]["components"],
            rows=batch["rows"],
            signed_report=signed,
            late_computations=late,
        ))
    report = wiring_service.assess(case_id, AssessInput(batches=batches), actor_id)
    return {
        "case_id": str(case_id), "created": created, "status": "decided",
        "summary": report["summary"],
        "stopped": [b["batch_id"] for b in report["stopped_batches"]],
    }


if __name__ == "__main__":
    settings.validate()
    pool.open(wait=True)
    try:
        print(json.dumps(seed_wiring_case(), ensure_ascii=False, indent=2, default=str))
    finally:
        pool.close()
