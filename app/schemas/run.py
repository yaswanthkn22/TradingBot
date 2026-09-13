from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict

from app.domain.enums import RunMode, RunStatus


class CreateRunRequest(BaseModel):
    template_id: uuid.UUID
    mode: RunMode | None = None
    broker_connection_id: uuid.UUID | None = None


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    broker_connection_id: uuid.UUID
    strategy_code: str
    mode: RunMode
    status: RunStatus
    created_at: datetime
    started_at: datetime | None = None
    ended_at: datetime | None = None
    start_failure_reason: str | None = None
    exit_reason: str | None = None
    completion_reason: str | None = None


class RunDetailResponse(RunResponse):
    parameters: dict[str, Any] | None = None
    open_legs_count: int = 0
    orders_count: int = 0

