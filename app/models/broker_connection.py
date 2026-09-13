from datetime import datetime
import uuid

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import BrokerCode, BrokerStatus, TokenStatus


class BrokerConnection(Base):
    __tablename__ = "broker_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    broker_code: Mapped[BrokerCode] = mapped_column(
        SAEnum(BrokerCode), default=BrokerCode.ZERODHA, nullable=False
    )
    broker_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    encrypted_api_key_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    encrypted_api_secret_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    encrypted_access_token_ref: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    token_status: Mapped[TokenStatus] = mapped_column(
        SAEnum(TokenStatus), default=TokenStatus.EXPIRED, nullable=False
    )
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    broker_status: Mapped[BrokerStatus] = mapped_column(
        SAEnum(BrokerStatus), default=BrokerStatus.UNAVAILABLE, nullable=False
    )
    last_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship("User", backref="broker_connections")

