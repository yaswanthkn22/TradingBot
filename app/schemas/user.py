from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.user import UserStatus


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    status: UserStatus
    created_at: datetime

