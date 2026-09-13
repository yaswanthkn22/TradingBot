from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from app.domain.enums import UserStatus


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    status: UserStatus
    created_at: datetime
