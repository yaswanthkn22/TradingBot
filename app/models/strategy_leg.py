from datetime import date, datetime
import uuid

from sqlalchemy import Date, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import LegStatus, LegType, OptionType


class StrategyLeg(Base):
    __tablename__ = "strategy_legs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    strategy_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("strategy_runs.id"), nullable=False, index=True
    )
    leg_type: Mapped[LegType] = mapped_column(SAEnum(LegType), nullable=False)
    instrument_token: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str] = mapped_column(String(16), default="NFO", nullable=False)
    tradingsymbol: Mapped[str] = mapped_column(String(64), nullable=False)
    strike: Mapped[float] = mapped_column(Float, nullable=False)
    option_type: Mapped[OptionType] = mapped_column(SAEnum(OptionType), nullable=False)
    expiry: Mapped[date] = mapped_column(Date, nullable=False)
    entry_reference_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    intended_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    current_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[LegStatus] = mapped_column(
        SAEnum(LegStatus), default=LegStatus.PLANNED, nullable=False
    )
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    strategy_run = relationship("StrategyRun", back_populates="legs")
    orders = relationship("Order", back_populates="strategy_leg")

