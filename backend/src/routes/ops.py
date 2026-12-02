from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.cache import client
from src.database import pool
from src.domain import contract, decision
from src.enums import Role
from src.models import audit
from src.principal import require


router = APIRouter(tags=["Operations"])


@router.get("/healthz")
def health():
    with pool.connection() as conn:
        conn.execute("SELECT 1").fetchone()
    client.ping()
    return {"status": "healthy", "project": contract.SLUG, "postgres": "ready", "redis": "ready"}


@router.get("/api/workflow")
def workflow():
    return {
        "project": contract.SLUG, "title": contract.TITLE, "method": contract.METHOD,
        "team": contract.TEAM, "workflow": contract.WORKFLOW, "downstream": contract.DOWNSTREAM,
        "resource": f"/api/{contract.RESOURCE}", "sample_file": contract.SAMPLE_FILE,
        "observation": contract.Observation.model_json_schema(),
        "parameters": contract.Parameters.model_json_schema(),
        "handoff_rule": decision.RULE,
        "wiring_reconciliation": {
            "summary": "换线探头的频带归属按同次触键对照跨批对到标准探头；枚举全部 5!=120 种接法，"
                       "返回舍弃对照最少的所有接法；旧归属仍唯一的批次照发，其余停发，已签报告留原依据，"
                       "失效批次按新归属重算并过 variance_kept>=0.82 原门槛才恢复，晚回旧计算不计。",
            "endpoints": [
                "POST /api/wiring/cases",
                "GET /api/wiring/cases",
                "GET /api/wiring/cases/{case_id}",
                "POST /api/wiring/cases/{case_id}/controls",
                "GET /api/wiring/cases/{case_id}/controls",
                "POST /api/wiring/cases/{case_id}/assess",
                "GET /api/wiring/cases/{case_id}/readback",
            ],
            "permutation_count": 120,
            "default_tolerance_rmse": 2.0,
            "gate_threshold": decision.RULE["threshold"],
            "demo_script": "python -m scripts.probe_wiring_incident",
        },
    }


@router.get("/api/audit")
def recent_audit(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    _user=Depends(require(Role.REVIEWER)),
):
    with pool.connection() as conn:
        return audit.recent(conn, limit)
