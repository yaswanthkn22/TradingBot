from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict


class StrategyDefinitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    version: str
    active: bool
    description: str | None = None


class TemplateCreateRequest(BaseModel):
    strategy_code: str
    name: str
    parameters: dict[str, Any]


class TemplateUpdateRequest(BaseModel):
    name: str | None = None
    parameters: dict[str, Any] | None = None


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    strategy_code: str
    name: str
    parameters: dict[str, Any]
    created_at: datetime
    updated_at: datetime

