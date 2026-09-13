from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.domain.enums import LegStatus, LegType
from app.models.pnl_snapshot import PnlSnapshot
from app.repositories.pnl_snapshot_repository import PnlSnapshotRepository
from app.repositories.strategy_leg_repository import StrategyLegRepository


class PnlService:
    def __init__(self, db: Session):
        self.db = db
        self.legs = StrategyLegRepository(db)
        self.pnl_snapshots = PnlSnapshotRepository(db)

    def calculate_pnl(
        self,
        run_id: uuid.UUID,
        current_quotes: dict[str, float],
        initial_combined_premium: float | None = None,
        trailing_activation_points: float = 40.0,
        trailing_lock_percentage: float = 80.0,
    ) -> dict[str, Any]:
        all_legs = self.legs.get_legs_for_run(run_id)
        open_legs = [l for l in all_legs if l.status in [LegStatus.OPEN, LegStatus.PARTIALLY_CLOSED]]

        # Combined premium of active short legs
        short_ce = next((l for l in open_legs if l.leg_type == LegType.SHORT_CE), None)
        short_pe = next((l for l in open_legs if l.leg_type == LegType.SHORT_PE), None)

        ce_ltp = current_quotes.get(short_ce.tradingsymbol, short_ce.entry_reference_price or 0.0) if short_ce else 0.0
        pe_ltp = current_quotes.get(short_pe.tradingsymbol, short_pe.entry_reference_price or 0.0) if short_pe else 0.0
        current_combined_premium = ce_ltp + pe_ltp

        # Auto-compute initial combined premium from entry prices if not explicitly provided
        if initial_combined_premium is None or initial_combined_premium <= 0:
            entry_ce = (short_ce.entry_reference_price or 0.0) if short_ce else 0.0
            entry_pe = (short_pe.entry_reference_price or 0.0) if short_pe else 0.0
            initial_combined_premium = entry_ce + entry_pe

        # Calculate unrealized P&L
        unrealized_pnl = 0.0
        for leg in open_legs:
            ltp = current_quotes.get(leg.tradingsymbol, leg.entry_reference_price or 0.0)
            ref = leg.entry_reference_price or ltp
            if leg.leg_type in [LegType.SHORT_CE, LegType.SHORT_PE]:
                # Short option: profit when price falls
                unrealized_pnl += (ref - ltp) * leg.current_quantity
            else:
                # Long hedge: profit when price rises
                unrealized_pnl += (ltp - ref) * leg.current_quantity

        # Profit points harvested from premium decay
        profit_points = initial_combined_premium - current_combined_premium

        # Read last snapshot for trailing stop state
        latest_snapshot = self.pnl_snapshots.get_latest(run_id)
        prev_max_profit = latest_snapshot.max_profit_points if latest_snapshot else 0.0
        prev_floor = latest_snapshot.trailing_floor_points if latest_snapshot else -25.0
        trailing_active = latest_snapshot.trailing_active if latest_snapshot else False

        # Trailing Stop Evaluation (activates at 40 points, monotonic floor)
        if not trailing_active and profit_points >= trailing_activation_points:
            trailing_active = True

        max_profit_points = max(prev_max_profit, profit_points)

        if trailing_active:
            new_floor = max_profit_points * (trailing_lock_percentage / 100.0)
            trailing_floor_points = max(prev_floor, new_floor)
        else:
            trailing_floor_points = prev_floor

        realized_pnl = latest_snapshot.realized_pnl if latest_snapshot else 0.0
        net_pnl = realized_pnl + unrealized_pnl

        return {
            "combined_premium": current_combined_premium,
            "profit_points": profit_points,
            "realized_pnl": realized_pnl,
            "unrealized_pnl": unrealized_pnl,
            "net_pnl": net_pnl,
            "max_profit_points": max_profit_points,
            "trailing_floor_points": trailing_floor_points,
            "trailing_active": trailing_active,
            "ce_ltp": ce_ltp,
            "pe_ltp": pe_ltp,
        }

    def capture_snapshot(
        self,
        run_id: uuid.UUID,
        pnl_data: dict[str, Any],
    ) -> PnlSnapshot:
        return self.pnl_snapshots.create(
            run_id=run_id,
            combined_premium=pnl_data["combined_premium"],
            realized_pnl=pnl_data["realized_pnl"],
            unrealized_pnl=pnl_data["unrealized_pnl"],
            net_pnl=pnl_data["net_pnl"],
            max_profit_points=pnl_data["max_profit_points"],
            trailing_floor_points=pnl_data["trailing_floor_points"],
            trailing_active=pnl_data["trailing_active"],
        )

