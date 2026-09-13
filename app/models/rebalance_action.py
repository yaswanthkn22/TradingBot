from datetime import datetime
import uuid

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import ActionReason, RebalanceStatus


class RebalanceAction(Base):
    __tablename__ = "rebalance_actions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("strategy_runs.id"), nullable=False, index=True
    )
    order_group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("order_groups.id"), nullable=True, index=True
    )
    action_reason: Mapped[ActionReason] = mapped_column(
        SAEnum(ActionReason), default=ActionReason.PREMIUM_IMBALANCE, nullable=False
    )
    winning_leg_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    losing_leg_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    old_instrument: Mapped[str | None] = mapped_column(String(64), nullable=True)
    new_instrument: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ce_premium: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe_premium: Mapped[float | None] = mapped_column(Float, nullable=True)
    imbalance_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[RebalanceStatus] = mapped_column(
        SAEnum(RebalanceStatus), default=RebalanceStatus.PLANNED, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    strategy_run = relationship("StrategyRun", back_populates="rebalance_actions")
    order_group = relationship("OrderGroup", back_populates="rebalance_action")

