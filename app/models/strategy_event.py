from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import JSON, DateTime, Enum as SAEnum, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import ActionReason, EventSeverity


class StrategyEvent(Base):
    __tablename__ = "strategy_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("strategy_runs.id"), nullable=False, index=True
    )
    action_reason: Mapped[ActionReason] = mapped_column(SAEnum(ActionReason), nullable=False)
    severity: Mapped[EventSeverity] = mapped_column(
        SAEnum(EventSeverity), default=EventSeverity.INFO, nullable=False
    )
    message: Mapped[str] = mapped_column(String(512), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    strategy_run = relationship("StrategyRun", back_populates="events")

