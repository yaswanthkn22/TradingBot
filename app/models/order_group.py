from datetime import datetime
import uuid

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import OrderGroupStatus, OrderGroupType


class OrderGroup(Base):
    __tablename__ = "order_groups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("strategy_runs.id"), nullable=False, index=True
    )
    group_type: Mapped[OrderGroupType] = mapped_column(SAEnum(OrderGroupType), nullable=False)
    status: Mapped[OrderGroupStatus] = mapped_column(
        SAEnum(OrderGroupStatus), default=OrderGroupStatus.PLANNED, nullable=False
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    strategy_run = relationship("StrategyRun", back_populates="order_groups")
    orders = relationship("Order", back_populates="order_group")
    rebalance_action = relationship("RebalanceAction", back_populates="order_group", uselist=False)

