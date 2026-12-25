from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    batch_id: str | None = None
    action_type: str
    permission_scope: str
    entity_type: str
    entity_id: str
    title: str
    rationale: str
    uncertainty_summary: dict[str, Any]
    expected_outcome: str
    action_snapshot: dict[str, Any]
    snapshot_hash: str
    status: str
    expires_at: datetime
    decided_at: datetime | None = None
    decision_note: str | None = None
    consumed_at: datetime | None = None
    executed_at: datetime | None = None
    execution_result: dict[str, Any]
    failure_reason: str | None = None
    version: int
    created_at: datetime


class ApproveRequest(BaseModel):
    snapshot_hash: str = Field(min_length=64, max_length=64)
    confirm: bool = False


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
