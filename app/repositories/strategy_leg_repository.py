from datetime import date, datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import LegStatus, LegType, OptionType
from app.models.strategy_leg import StrategyLeg


class StrategyLegRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, leg_id: uuid.UUID) -> StrategyLeg | None:
        return self.db.get(StrategyLeg, leg_id)

    def get_legs_for_run(self, run_id: uuid.UUID) -> list[StrategyLeg]:
        stmt = select(StrategyLeg).where(StrategyLeg.strategy_run_id == run_id)
        return list(self.db.scalars(stmt).all())

    def get_open_legs(self, run_id: uuid.UUID) -> list[StrategyLeg]:
        stmt = select(StrategyLeg).where(
            StrategyLeg.strategy_run_id == run_id,
            StrategyLeg.status.in_([LegStatus.OPEN, LegStatus.PARTIALLY_CLOSED]),
        )
        return list(self.db.scalars(stmt).all())

    def create_leg(
        self,
        run_id: uuid.UUID,
        leg_type: LegType,
        instrument_token: str,
        tradingsymbol: str,
        strike: float,
        option_type: OptionType,
        expiry: date,
        intended_quantity: int,
        entry_reference_price: float | None = None,
        exchange: str = "NFO",
    ) -> StrategyLeg:
        leg = StrategyLeg(
            strategy_run_id=run_id,
            leg_type=leg_type,
            instrument_token=instrument_token,
            exchange=exchange,
            tradingsymbol=tradingsymbol,
            strike=strike,
            option_type=option_type,
            expiry=expiry,
            intended_quantity=intended_quantity,
            current_quantity=0,
            status=LegStatus.PLANNED,
            entry_reference_price=entry_reference_price,
        )
        self.db.add(leg)
        self.db.commit()
        self.db.refresh(leg)
        return leg

    def mark_open(
        self, leg_id: uuid.UUID, filled_qty: int, entry_price: float | None = None
    ) -> StrategyLeg | None:
        leg = self.get_by_id(leg_id)
        if leg:
            leg.current_quantity = filled_qty
            leg.status = LegStatus.OPEN
            leg.opened_at = datetime.now(timezone.utc)
            if entry_price is not None:
                leg.entry_reference_price = entry_price
            self.db.commit()
            self.db.refresh(leg)
        return leg

    def mark_closed(self, leg_id: uuid.UUID) -> StrategyLeg | None:
        leg = self.get_by_id(leg_id)
        if leg:
            leg.current_quantity = 0
            leg.status = LegStatus.CLOSED
            leg.closed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(leg)
        return leg

