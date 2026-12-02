"""End-to-end API tests for the probe-wiring reconciliation subsystem."""
import uuid

from src.domain.wiring import wiring_code
from src.domain.wiring_scenario import (
    W_B_NEW,
    W_B_OLD,
    W_C_NEW_1,
    W_C_NEW_2,
    W_C_OLD,
    W_D_NEW,
    build_scenario,
)


def _assess_batches():
    scenario = build_scenario()
    batches = []
    for batch in scenario["batches"]:
        batches.append({
            "batch_id": batch["batch_id"],
            "batch_name": batch["batch_name"],
            "probe_id": batch["probe_id"],
            "old_wiring": batch["old_attribution"]["wiring"],
            "components": batch["parameters"]["components"],
            "rows": batch["rows"],
            "signed_report": batch["signed_report"],
            "late_computations": [
                {key: item[key] for key in
                 ("computation_id", "run_id", "bound_wiring", "variance_kept", "returned_late")}
                for item in batch["late_computations"]
            ],
        })
    return scenario, batches


def test_full_canonical_incident_over_http(client, auth):
    headers = auth("analyst")
    name = f"api-wiring-{uuid.uuid4().hex[:12]}"

    created = client.post("/api/wiring/cases", headers=headers,
                          json={"name": name, "threshold": 0.82, "tolerance": 2.0})
    assert created.status_code == 201, created.text
    case_id = created.json()["id"]

    scenario, batches = _assess_batches()
    controls = scenario["controls"]

    ingested = client.post(f"/api/wiring/cases/{case_id}/controls", headers=headers,
                           json={"controls": controls})
    assert ingested.status_code == 200, ingested.text
    assert ingested.json() == {"case_id": case_id, "received": 41, "control_count": 41}

    # Re-ingestion is an idempotent upsert keyed by (case, control_id).
    again = client.post(f"/api/wiring/cases/{case_id}/controls", headers=headers,
                        json={"controls": controls[:5]})
    assert again.status_code == 200, again.text
    assert again.json()["control_count"] == 41

    listed = client.get(f"/api/wiring/cases/{case_id}/controls?limit=1000", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 41

    assessed = client.post(f"/api/wiring/cases/{case_id}/assess", headers=headers,
                           json={"batches": batches})
    assert assessed.status_code == 200, assessed.text
    report = assessed.json()
    assert report["summary"] == {
        "batch_total": 4, "continuing": 1, "resumed": 1, "stopped": 2,
        "frozen_signed_reports": 3, "ignored_stale_computations": 1,
        "control_total": 41, "late_control_total": 23,
    }

    readback = client.get(f"/api/wiring/cases/{case_id}/readback", headers=headers)
    assert readback.status_code == 200
    body = readback.json()
    by_id = {d["batch_id"]: d for d in body["decisions"]}

    assert by_id["BAT-ALPHA-01"]["state"] == "continue_release"
    assert by_id["BAT-ALPHA-01"]["confirmed_wiring"] == [0, 1, 2, 4, 3]

    beta = by_id["BAT-BETA-02"]
    assert beta["state"] == "resumed"
    assert beta["confirmed_wiring"] == list(W_B_NEW)
    assert beta["recompute"]["gate_passed"] is True
    assert beta["frozen_signed_report"]["attribution_code"] == wiring_code(W_B_OLD)
    assert beta["stale_computations"][0]["ignored"] is True

    gamma = by_id["BAT-GAMMA-03"]
    assert gamma["state"] == "held_ambiguous"
    assert {o["code"] for o in gamma["reconciliation"]["optimal_wirings"]} == {
        wiring_code(W_C_NEW_1), wiring_code(W_C_NEW_2)}
    assert gamma["frozen_signed_report"]["attribution_code"] == wiring_code(W_C_OLD)

    delta = by_id["BAT-DELTA-04"]
    assert delta["state"] == "held_conflict"
    assert delta["confirmed_wiring"] == list(W_D_NEW)
    assert delta["recompute"]["variance_kept"] < 0.82
    assert delta["recompute"]["gate_passed"] is False

    stopped = {item["batch_id"]: item for item in body["stopped_batches"]}
    assert set(stopped) == {"BAT-GAMMA-03", "BAT-DELTA-04"}
    assert {"CTL-C1-LA01", "CTL-C2-LA04", "CTL-C-ON02"} <= set(stopped["BAT-GAMMA-03"]["involved_control_ids"])
    assert "CTL-D-LA06" in stopped["BAT-DELTA-04"]["involved_control_ids"]

    detail = client.get(f"/api/wiring/cases/{case_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["status"] == "decided"
    assert detail.json()["control_count"] == 41
    assert detail.json()["decision_count"] == 4

    # New arrivals after a decision snapshot are rejected; a fresh case is used.
    late_only = [c for c in controls if c["wave"] == "late"][:1]
    rejected = client.post(f"/api/wiring/cases/{case_id}/controls", headers=headers,
                          json={"controls": late_only})
    assert rejected.status_code == 409
    assert rejected.json()["code"] == "case_decided"

    cases = client.get("/api/wiring/cases", headers=headers)
    assert cases.status_code == 200
    assert any(c["id"] == case_id for c in cases.json())


def test_reader_cannot_create_case(client, auth):
    headers = auth("reader")
    response = client.post("/api/wiring/cases", headers=headers,
                           json={"name": "reader-should-not-create"})
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_invalid_control_vector_rejected(client, auth):
    headers = auth("analyst")
    created = client.post("/api/wiring/cases", headers=headers, json={"name": f"bad-{uuid.uuid4().hex[:8]}"})
    case_id = created.json()["id"]
    bad = [{
        "control_id": "CTL-BAD-1", "event_id": "KEV-1", "probe_id": "P-X",
        "wave": "on_time", "arrived_seq": 1,
        "recorded": [1.0, 2.0, 3.0],  # wrong length
        "standard": [1.0, 2.0, 3.0, 4.0, 5.0],
    }]
    response = client.post(f"/api/wiring/cases/{case_id}/controls", headers=headers,
                           json={"controls": bad})
    assert response.status_code == 422


def test_readback_unknown_case_404(client, auth):
    headers = auth("analyst")
    response = client.get(f"/api/wiring/cases/{uuid.uuid4()}/readback", headers=headers)
    assert response.status_code == 404
    assert response.json()["code"] == "wiring_case_missing"


def test_assess_without_controls_conflict(client, auth):
    headers = auth("analyst")
    created = client.post("/api/wiring/cases", headers=headers, json={"name": f"empty-{uuid.uuid4().hex[:8]}"})
    case_id = created.json()["id"]
    batch = {
        "batch_id": "B1", "batch_name": "b1", "probe_id": "P1",
        "old_wiring": [0, 1, 2, 3, 4], "components": 2,
    }
    response = client.post(f"/api/wiring/cases/{case_id}/assess", headers=headers,
                           json={"batches": [batch]})
    assert response.status_code == 409
    assert response.json()["code"] == "no_controls"


def test_login_and_health_stack(client):
    # The full auth path works against the local Redis quota + Postgres.
    response = client.post("/api/auth/login",
                           json={"username": "reviewer", "password": "Local-piano-2026!"})
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "reviewer"
