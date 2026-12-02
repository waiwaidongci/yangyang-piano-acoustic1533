"""Request/response schemas for probe-wiring reconciliation."""
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.domain.contract import Observation


class CaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=3, max_length=120, pattern=r"^[^/\\]+$")
    threshold: float = Field(0.82, ge=0.0, le=1.0)
    tolerance: float = Field(2.0, ge=0.0, le=20.0)


class CaseItem(BaseModel):
    id: UUID
    name: str
    threshold: float
    tolerance: float
    status: str
    created_by: UUID | None
    created_at: datetime
    decided_at: datetime | None
    control_count: int | None = None
    decision_count: int | None = None


class ControlInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    control_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    event_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    probe_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    wave: str = Field("on_time", pattern=r"^(on_time|late)$")
    arrived_seq: int = Field(0, ge=0, le=1_000_000)
    recorded: list[float] = Field(min_length=5, max_length=5)
    standard: list[float] = Field(min_length=5, max_length=5)


class ControlBatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    controls: list[ControlInput] = Field(min_length=1, max_length=2000)


class LateComputationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    computation_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    run_id: str | None = Field(None, max_length=64)
    bound_wiring: list[int] = Field(min_length=5, max_length=5)
    variance_kept: float | None = Field(None, ge=0.0, le=1.0)
    returned_late: bool = True


class SignedReportInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    report_id: str = Field(min_length=1, max_length=64)
    run_id: str | None = None
    verdict: str = Field("approve", pattern=r"^(approve|reject)$")
    attribution_code: str | None = None
    wiring: list[int] | None = Field(None, min_length=5, max_length=5)
    variance_kept: float | None = Field(None, ge=0.0, le=1.0)
    dataset_sha256: str | None = Field(None, min_length=64, max_length=64)
    note: str | None = Field(None, max_length=600)


class BatchAssessmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    batch_name: str = Field(min_length=1, max_length=120)
    probe_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    old_wiring: list[int] = Field(min_length=5, max_length=5)
    components: int = Field(2, ge=1, le=5)
    rows: list[Observation] | None = Field(None, min_length=35, max_length=5000)
    dataset_id: UUID | None = None
    signed_report: SignedReportInput | None = None
    late_computations: list[LateComputationInput] = Field(default_factory=list)


class AssessInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batches: list[BatchAssessmentInput] = Field(min_length=1, max_length=200)


class ControlItem(BaseModel):
    control_id: str
    probe_id: str
    event_id: str
    wave: str
    arrived_seq: int
    payload: dict[str, Any]
    created_at: datetime
