from datetime import datetime
import uuid

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.domain.enums import RunMode, RunStatus


class StrategyRun(Base):
    __tablename__ = "strategy_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    broker_connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("broker_connections.id"), nullable=False, index=True
    )
    strategy_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("strategy_definitions.code"), nullable=False
    )
    mode: Mapped[RunMode] = mapped_column(SAEnum(RunMode), default=RunMode.PAPER, nullable=False)
    status: Mapped[RunStatus] = mapped_column(
        SAEnum(RunStatus), default=RunStatus.DRAFT, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    start_failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    completion_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)

    user = relationship("User", backref="strategy_runs")
    broker_connection = relationship("BrokerConnection", backref="strategy_runs")
    strategy_definition = relationship("StrategyDefinition")
    snapshot = relationship("StrategyRunConfigurationSnapshot", back_populates="strategy_run", uselist=False)
    legs = relationship("StrategyLeg", back_populates="strategy_run")
    order_groups = relationship("OrderGroup", back_populates="strategy_run")
    rebalance_actions = relationship("RebalanceAction", back_populates="strategy_run")
    events = relationship("StrategyEvent", back_populates="strategy_run")
    pnl_snapshots = relationship("PnlSnapshot", back_populates="strategy_run")

