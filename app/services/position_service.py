from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.domain.enums import LegStatus, LegType
from app.gateways.broker_gateway import BrokerPosition
from app.models.strategy_leg import StrategyLeg
from app.repositories.strategy_leg_repository import StrategyLegRepository


class PositionService:
    def __init__(self, db: Session):
        self.db = db
        self.legs = StrategyLegRepository(db)

    def get_open_legs(self, run_id: uuid.UUID) -> list[StrategyLeg]:
        return self.legs.get_open_legs(run_id)

    def get_all_legs(self, run_id: uuid.UUID) -> list[StrategyLeg]:
        return self.legs.get_legs_for_run(run_id)

    def get_short_legs(self, run_id: uuid.UUID) -> list[StrategyLeg]:
        all_legs = self.get_open_legs(run_id)
        return [leg for leg in all_legs if leg.leg_type in [LegType.SHORT_CE, LegType.SHORT_PE]]

    def get_hedge_legs(self, run_id: uuid.UUID) -> list[StrategyLeg]:
        all_legs = self.get_open_legs(run_id)
        return [leg for leg in all_legs if leg.leg_type in [LegType.HEDGE_CE, LegType.HEDGE_PE]]

    def reconcile_positions(
        self, run_id: uuid.UUID, broker_positions: list[BrokerPosition]
    ) -> dict[str, Any]:
        """
        Reconciles open strategy legs with broker or simulated positions.
        """
        open_legs = self.get_open_legs(run_id)
        broker_map = {p.tradingsymbol: p.quantity for p in broker_positions}

        discrepancies = []
        for leg in open_legs:
            broker_qty = broker_map.get(leg.tradingsymbol, 0)
            expected_qty = (
                -leg.current_quantity
                if leg.leg_type in [LegType.SHORT_CE, LegType.SHORT_PE]
                else leg.current_quantity
            )
            if broker_qty != expected_qty:
                discrepancies.append({
                    "tradingsymbol": leg.tradingsymbol,
                    "expected": expected_qty,
                    "actual": broker_qty,
                })

        return {
            "reconciled": len(discrepancies) == 0,
            "open_legs_count": len(open_legs),
            "discrepancies": discrepancies,
        }
