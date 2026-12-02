"""Probe-wiring reconciliation endpoints.

Analysts create a case and ingest same-keystroke controls / submit the batch
assessment; every authenticated role can read the persisted shift readback
(stop reasons and the involved controls).
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.enums import Role
from src.principal import current_user, require
from src.schemas.wiring import (
    AssessInput,
    CaseCreate,
    CaseItem,
    ControlBatchInput,
    ControlItem,
)
from src.services import wiring as wiring_service

router = APIRouter(prefix="/wiring/cases", tags=["Probe wiring reconciliation"])


@router.post("", response_model=CaseItem, status_code=201)
def create_case(data: CaseCreate, user=Depends(require(Role.ANALYST))):
    return wiring_service.create_case(data, user["id"])


@router.get("", response_model=list[CaseItem])
def list_cases(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return wiring_service.list_cases(limit, offset)


@router.get("/{case_id}")
def case_detail(case_id: UUID, _user=Depends(current_user)):
    return wiring_service.case_detail(case_id)


@router.post("/{case_id}/controls")
def add_controls(
    case_id: UUID,
    data: ControlBatchInput,
    user=Depends(require(Role.ANALYST)),
):
    return wiring_service.add_controls(case_id, data, user["id"])


@router.get("/{case_id}/controls", response_model=list[ControlItem])
def list_controls(
    case_id: UUID,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return wiring_service.list_controls(case_id, limit, offset)


@router.post("/{case_id}/assess")
def assess(case_id: UUID, data: AssessInput, user=Depends(require(Role.ANALYST))):
    return wiring_service.assess(case_id, data, user["id"])


@router.get("/{case_id}/readback")
def readback(case_id: UUID, _user=Depends(current_user)):
    return wiring_service.readback(case_id)
