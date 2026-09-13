from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.domain.enums import OrderOperation, OrderStatus, OrderType, TransactionType
from app.models.order import Order


class OrderRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, order_id: uuid.UUID) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.id == order_id)
            .options(joinedload(Order.fills))
        )
        return self.db.scalar(stmt)

    def get_by_broker_id(self, broker_order_id: str) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.broker_order_id == broker_order_id)
            .options(joinedload(Order.fills))
        )
        return self.db.scalar(stmt)

    def get_orders_for_group(self, order_group_id: uuid.UUID) -> list[Order]:
        stmt = (
            select(Order)
            .where(Order.order_group_id == order_group_id)
            .options(joinedload(Order.fills))
            .order_by(Order.submitted_at.asc())
        )
        return list(self.db.scalars(stmt).unique().all())

    def get_unresolved_orders(self, order_group_id: uuid.UUID) -> list[Order]:
        stmt = (
            select(Order)
            .where(
                Order.order_group_id == order_group_id,
                Order.status.in_([
                    OrderStatus.PLANNED,
                    OrderStatus.ACCEPTED,
                    OrderStatus.OPEN,
                    OrderStatus.PARTIALLY_FILLED,
                    OrderStatus.UNKNOWN,
                ]),
            )
        )
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        order_group_id: uuid.UUID,
        strategy_leg_id: uuid.UUID | None,
        operation: OrderOperation,
        transaction_type: TransactionType,
        requested_quantity: int,
        requested_price: float | None = None,
        order_type: OrderType = OrderType.MARKET,
    ) -> Order:
        order = Order(
            order_group_id=order_group_id,
            strategy_leg_id=strategy_leg_id,
            operation=operation,
            transaction_type=transaction_type,
            requested_quantity=requested_quantity,
            requested_price=requested_price,
            order_type=order_type,
            status=OrderStatus.PLANNED,
        )
        self.db.add(order)
        self.db.commit()
        self.db.refresh(order)
        return order

    def mark_submitted(self, order_id: uuid.UUID, broker_order_id: str | None = None) -> Order | None:
        order = self.get_by_id(order_id)
        if order:
            order.status = OrderStatus.ACCEPTED if broker_order_id else OrderStatus.OPEN
            order.broker_order_id = broker_order_id
            order.submitted_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(order)
        return order

    def mark_filled(
        self,
        order_id: uuid.UUID,
        filled_quantity: int,
        average_fill_price: float,
    ) -> Order | None:
        order = self.get_by_id(order_id)
        if order:
            order.status = OrderStatus.FILLED
            order.filled_quantity = filled_quantity
            order.average_fill_price = average_fill_price
            order.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(order)
        return order

    def mark_failed(
        self,
        order_id: uuid.UUID,
        rejection_reason: str,
        is_submission_failure: bool = False,
    ) -> Order | None:
        order = self.get_by_id(order_id)
        if order:
            order.status = (
                OrderStatus.SUBMISSION_FAILED
                if is_submission_failure
                else OrderStatus.REJECTED
            )
            order.rejection_reason = rejection_reason
            order.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(order)
        return order

