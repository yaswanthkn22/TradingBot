from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from app.domain.enums import BrokerCode, BrokerStatus, TokenStatus


class SaveCredentialsRequest(BaseModel):
    broker_user_id: str
    api_key: str
    api_secret: str
    broker_code: BrokerCode = BrokerCode.ZERODHA


class BrokerStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None
    broker_code: BrokerCode
    broker_user_id: str
    token_status: TokenStatus
    broker_status: BrokerStatus
    token_expires_at: datetime | None = None
    last_validated_at: datetime | None = None
    ready_to_trade: bool = False

