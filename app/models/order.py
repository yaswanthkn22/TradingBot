from datetime import datetime
import uuid

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import OrderOperation, OrderStatus, OrderType, TransactionType


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_group_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("order_groups.id"), nullable=False, index=True
    )
    strategy_leg_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("strategy_legs.id"), nullable=True, index=True
    )
    broker_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    operation: Mapped[OrderOperation] = mapped_column(SAEnum(OrderOperation), nullable=False)
    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(OrderStatus), default=OrderStatus.PLANNED, nullable=False
    )
    transaction_type: Mapped[TransactionType] = mapped_column(SAEnum(TransactionType), nullable=False)
    order_type: Mapped[OrderType] = mapped_column(SAEnum(OrderType), default=OrderType.MARKET, nullable=False)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    filled_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requested_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    average_fill_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order_group = relationship("OrderGroup", back_populates="orders")
    strategy_leg = relationship("StrategyLeg", back_populates="orders")
    fills = relationship("Fill", back_populates="order")

