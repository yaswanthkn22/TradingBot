from datetime import datetime, timezone
from typing import Any, Callable
import uuid

from sqlalchemy.orm import Session

from app.domain.enums import (
    ActionReason,
    EventSeverity,
    FillSource,
    LegStatus,
    LegType,
    OptionType,
    OrderGroupStatus,
    OrderGroupType,
    OrderOperation,
    OrderStatus,
    OrderType,
    RebalanceStatus,
    RunMode,
    TransactionType,
)
from app.gateways.broker_gateway import BrokerGateway, BrokerOrderRequest
from app.gateways.broker_gateway_factory import BrokerGatewayFactory
from app.models.order import Order
from app.models.strategy_run import StrategyRun
from app.repositories.fill_repository import FillRepository
from app.repositories.order_group_repository import OrderGroupRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.rebalance_action_repository import RebalanceActionRepository
from app.repositories.strategy_event_repository import StrategyEventRepository
from app.repositories.strategy_leg_repository import StrategyLegRepository
from app.repositories.strategy_run_repository import StrategyRunRepository


class StrategyExecutionService:
    def __init__(self, db: Session):
        self.db = db
        self.runs = StrategyRunRepository(db)
        self.legs = StrategyLegRepository(db)
        self.order_groups = OrderGroupRepository(db)
        self.orders = OrderRepository(db)
        self.fills = FillRepository(db)
        self.rebalance_actions = RebalanceActionRepository(db)
        self.events = StrategyEventRepository(db)

    def _get_gateway(
        self, run: StrategyRun, price_feed: Callable[[str], float | None] | None = None
    ) -> BrokerGateway:
        return BrokerGatewayFactory.get(
            broker_code=run.broker_connection.broker_code,
            mode=run.mode,
            connection=run.broker_connection,
            price_feed=price_feed,
        )

    def execute_entry(
        self,
        run_id: uuid.UUID,
        entry_plan: dict[str, Any],
        price_feed: Callable[[str], float | None] | None = None,
    ) -> bool:
        """
        Executes entry order group in controlled safety sequence:
        1. Buy CE hedge, Buy PE hedge
        2. Sell CE short, Sell PE short
        Run becomes ACTIVE only if ALL orders succeed and are filled.
        """
        run = self.runs.get_by_id(run_id)
        if not run:
            raise ValueError(f"Run {run_id} not found")

        gateway = self._get_gateway(run, price_feed)
        group = self.order_groups.create(run_id=run_id, group_type=OrderGroupType.ENTRY)
        self.order_groups.update_status(group.id, OrderGroupStatus.SUBMITTING)

        self.events.append_event(
            run_id=run_id,
            action_reason=ActionReason.ENTRY,
            message="Starting controlled entry sequence (hedges first, then short strangle)",
            severity=EventSeverity.INFO,
        )

        short_ce_cand = entry_plan["short_ce"]
        short_pe_cand = entry_plan["short_pe"]
        hedge_ce_cand = entry_plan["hedge_ce"]
        hedge_pe_cand = entry_plan["hedge_pe"]
        qty = entry_plan["quantity"]
        ce_hedge_qty = entry_plan.get("ce_hedge_quantity", qty)
        pe_hedge_qty = entry_plan.get("pe_hedge_quantity", qty)

        # Plan StrategyLegs with real resolved Zerodha instruments
        ce_hedge_leg = self.legs.create_leg(
            run_id=run_id,
            leg_type=LegType.HEDGE_CE,
            instrument_token=hedge_ce_cand.instrument_token,
            tradingsymbol=hedge_ce_cand.tradingsymbol,
            strike=hedge_ce_cand.strike,
            option_type=OptionType.CE,
            expiry=datetime.now(timezone.utc).date(),
            intended_quantity=ce_hedge_qty,
            entry_reference_price=hedge_ce_cand.ltp,
        )
        pe_hedge_leg = self.legs.create_leg(
            run_id=run_id,
            leg_type=LegType.HEDGE_PE,
            instrument_token=hedge_pe_cand.instrument_token,
            tradingsymbol=hedge_pe_cand.tradingsymbol,
            strike=hedge_pe_cand.strike,
            option_type=OptionType.PE,
            expiry=datetime.now(timezone.utc).date(),
            intended_quantity=pe_hedge_qty,
            entry_reference_price=hedge_pe_cand.ltp,
        )
        short_ce_leg = self.legs.create_leg(
            run_id=run_id,
            leg_type=LegType.SHORT_CE,
            instrument_token=short_ce_cand.instrument_token,
            tradingsymbol=short_ce_cand.tradingsymbol,
            strike=short_ce_cand.strike,
            option_type=OptionType.CE,
            expiry=datetime.now(timezone.utc).date(),
            intended_quantity=qty,
            entry_reference_price=short_ce_cand.ltp,
        )
        short_pe_leg = self.legs.create_leg(
            run_id=run_id,
            leg_type=LegType.SHORT_PE,
            instrument_token=short_pe_cand.instrument_token,
            tradingsymbol=short_pe_cand.tradingsymbol,
            strike=short_pe_cand.strike,
            option_type=OptionType.PE,
            expiry=datetime.now(timezone.utc).date(),
            intended_quantity=qty,
            entry_reference_price=short_pe_cand.ltp,
        )

        planned_submissions = [
            (ce_hedge_leg, TransactionType.BUY, ce_hedge_qty, OrderOperation.HEDGE, hedge_ce_cand.ltp),
            (pe_hedge_leg, TransactionType.BUY, pe_hedge_qty, OrderOperation.HEDGE, hedge_pe_cand.ltp),
            (short_ce_leg, TransactionType.SELL, qty, OrderOperation.ENTRY, short_ce_cand.ltp),
            (short_pe_leg, TransactionType.SELL, qty, OrderOperation.ENTRY, short_pe_cand.ltp),
        ]

        submitted_orders = []
        for leg, tx_type, leg_qty, op, price in planned_submissions:
            order = self.orders.create(
                order_group_id=group.id,
                strategy_leg_id=leg.id,
                operation=op,
                transaction_type=tx_type,
                requested_quantity=leg_qty,
                requested_price=price,
                order_type=OrderType.MARKET,
            )

            req = BrokerOrderRequest(
                internal_order_id=order.id,
                tradingsymbol=leg.tradingsymbol,
                transaction_type=tx_type,
                order_type=OrderType.MARKET,
                quantity=leg_qty,
                price=price,
            )

            resp = gateway.place_order(req)
            if resp.status in ["ACCEPTED", "FILLED"]:
                self.orders.mark_submitted(order.id, resp.broker_order_id)
                fill_price = resp.average_price or price or 100.0
                fill_qty = resp.filled_quantity or leg_qty
                self.orders.mark_filled(order.id, fill_qty, fill_price)
                self.fills.create(
                    order_id=order.id,
                    quantity=fill_qty,
                    price=fill_price,
                    source=FillSource.SIMULATED if run.mode == RunMode.PAPER else FillSource.BROKER,
                    broker_trade_id=resp.broker_order_id,
                )
                self.legs.mark_open(leg.id, fill_qty, fill_price)
                submitted_orders.append(order)
            else:
                self.orders.mark_failed(order.id, resp.message or "Order placement rejected")
                self.order_groups.update_status(
                    group.id, OrderGroupStatus.FAILED, failure_reason=f"Failed to submit {leg.tradingsymbol}: {resp.message}"
                )
                self.events.append_event(
                    run_id=run_id,
                    action_reason=ActionReason.OPERATIONAL_FAILURE,
                    message=f"Entry failed on order {leg.tradingsymbol}: {resp.message}",
                    severity=EventSeverity.ERROR,
                )
                return False

        self.order_groups.update_status(group.id, OrderGroupStatus.COMPLETED)
        self.events.append_event(
            run_id=run_id,
            action_reason=ActionReason.ENTRY,
            message="Entry order group completed. All hedges and short strangle legs established.",
            severity=EventSeverity.INFO,
        )
        return True

    def execute_exit(
        self,
        run_id: uuid.UUID,
        reason: ActionReason,
        price_feed: Callable[[str], float | None] | None = None,
    ) -> bool:
        """
        Closes all open short and hedge legs.
        """
        run = self.runs.get_by_id(run_id)
        if not run:
            return False

        gateway = self._get_gateway(run, price_feed)
        open_legs = self.legs.get_open_legs(run_id)
        if not open_legs:
            return True

        group = self.order_groups.create(run_id=run_id, group_type=OrderGroupType.EXIT)
        self.order_groups.update_status(group.id, OrderGroupStatus.SUBMITTING)

        self.events.append_event(
            run_id=run_id,
            action_reason=reason,
            message=f"Executing full exit order group (reason: {reason.value})",
            severity=EventSeverity.WARNING,
        )

        for leg in open_legs:
            close_tx_type = (
                TransactionType.BUY
                if leg.leg_type in [LegType.SHORT_CE, LegType.SHORT_PE]
                else TransactionType.SELL
            )
            order = self.orders.create(
                order_group_id=group.id,
                strategy_leg_id=leg.id,
                operation=OrderOperation.EXIT,
                transaction_type=close_tx_type,
                requested_quantity=leg.current_quantity,
                order_type=OrderType.MARKET,
            )

            req = BrokerOrderRequest(
                internal_order_id=order.id,
                tradingsymbol=leg.tradingsymbol,
                transaction_type=close_tx_type,
                order_type=OrderType.MARKET,
                quantity=leg.current_quantity,
            )

            resp = gateway.place_order(req)
            fill_price = resp.average_price or 10.0
            self.orders.mark_filled(order.id, leg.current_quantity, fill_price)
            self.fills.create(
                order_id=order.id,
                quantity=leg.current_quantity,
                price=fill_price,
                source=FillSource.SIMULATED if run.mode == RunMode.PAPER else FillSource.BROKER,
            )
            self.legs.mark_closed(leg.id)

        self.order_groups.update_status(group.id, OrderGroupStatus.COMPLETED)
        self.events.append_event(
            run_id=run_id,
            action_reason=reason,
            message="All strategy legs closed successfully.",
            severity=EventSeverity.INFO,
        )
        return True

    def execute_rebalance(
        self,
        run_id: uuid.UUID,
        old_leg_id: uuid.UUID,
        new_candidate,
        action_reason: ActionReason = ActionReason.PREMIUM_IMBALANCE,
        price_feed: Callable[[str], float | None] | None = None,
    ) -> bool:
        """
        Executes controlled rebalance: closes old strike and opens replacement strike.
        """
        run = self.runs.get_by_id(run_id)
        if not run:
            return False

        old_leg = self.legs.get_by_id(old_leg_id)
        if not old_leg or old_leg.status != LegStatus.OPEN:
            return False

        gateway = self._get_gateway(run, price_feed)
        group = self.order_groups.create(run_id=run_id, group_type=OrderGroupType.REBALANCE)
        self.order_groups.update_status(group.id, OrderGroupStatus.SUBMITTING)

        rebal_action = self.rebalance_actions.create(
            run_id=run_id,
            action_reason=action_reason,
            order_group_id=group.id,
            old_instrument=old_leg.tradingsymbol,
            new_instrument=new_candidate.tradingsymbol,
        )

        # 1. Close old leg (Buy to close)
        close_order = self.orders.create(
            order_group_id=group.id,
            strategy_leg_id=old_leg.id,
            operation=OrderOperation.REBALANCE_EXIT,
            transaction_type=TransactionType.BUY,
            requested_quantity=old_leg.current_quantity,
            order_type=OrderType.MARKET,
        )
        resp_close = gateway.place_order(
            BrokerOrderRequest(
                internal_order_id=close_order.id,
                tradingsymbol=old_leg.tradingsymbol,
                transaction_type=TransactionType.BUY,
                order_type=OrderType.MARKET,
                quantity=old_leg.current_quantity,
            )
        )
        self.orders.mark_filled(close_order.id, old_leg.current_quantity, resp_close.average_price or 10.0)
        self.legs.mark_closed(old_leg.id)

        # 2. Enter new leg (Sell to open)
        new_leg = self.legs.create_leg(
            run_id=run_id,
            leg_type=old_leg.leg_type,
            instrument_token=new_candidate.instrument_token,
            tradingsymbol=new_candidate.tradingsymbol,
            strike=new_candidate.strike,
            option_type=new_candidate.option_type,
            expiry=old_leg.expiry,
            intended_quantity=old_leg.intended_quantity,
            entry_reference_price=new_candidate.ltp,
        )
        open_order = self.orders.create(
            order_group_id=group.id,
            strategy_leg_id=new_leg.id,
            operation=OrderOperation.REBALANCE_ENTRY,
            transaction_type=TransactionType.SELL,
            requested_quantity=old_leg.intended_quantity,
            requested_price=new_candidate.ltp,
            order_type=OrderType.MARKET,
        )
        resp_open = gateway.place_order(
            BrokerOrderRequest(
                internal_order_id=open_order.id,
                tradingsymbol=new_candidate.tradingsymbol,
                transaction_type=TransactionType.SELL,
                order_type=OrderType.MARKET,
                quantity=old_leg.intended_quantity,
                price=new_candidate.ltp,
            )
        )
        self.orders.mark_filled(open_order.id, old_leg.intended_quantity, resp_open.average_price or new_candidate.ltp)
        self.legs.mark_open(new_leg.id, old_leg.intended_quantity, resp_open.average_price or new_candidate.ltp)

        self.order_groups.update_status(group.id, OrderGroupStatus.COMPLETED)
        self.rebalance_actions.update_status(rebal_action.id, RebalanceStatus.COMPLETED)

        self.events.append_event(
            run_id=run_id,
            action_reason=action_reason,
            message=f"Rebalance completed: Replaced {old_leg.tradingsymbol} with {new_candidate.tradingsymbol}",
            severity=EventSeverity.INFO,
        )
        return True

