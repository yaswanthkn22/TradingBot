from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.domain.enums import OrderGroupStatus, OrderGroupType
from app.models.order_group import OrderGroup


class OrderGroupRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, group_id: uuid.UUID) -> OrderGroup | None:
        stmt = (
            select(OrderGroup)
            .where(OrderGroup.id == group_id)
            .options(joinedload(OrderGroup.orders))
        )
        return self.db.scalar(stmt)

    def get_active_order_group(self, run_id: uuid.UUID) -> OrderGroup | None:
        stmt = (
            select(OrderGroup)
            .where(
                OrderGroup.strategy_run_id == run_id,
                OrderGroup.status.in_([
                    OrderGroupStatus.PLANNED,
                    OrderGroupStatus.SUBMITTING,
                    OrderGroupStatus.RECONCILING,
                ]),
            )
            .order_by(OrderGroup.created_at.desc())
        )
        return self.db.scalar(stmt)

    def list_by_run_id(self, run_id: uuid.UUID) -> list[OrderGroup]:
        stmt = (
            select(OrderGroup)
            .where(OrderGroup.strategy_run_id == run_id)
            .options(joinedload(OrderGroup.orders))
            .order_by(OrderGroup.created_at.desc())
        )
        return list(self.db.scalars(stmt).unique().all())

    def create(
        self,
        run_id: uuid.UUID,
        group_type: OrderGroupType,
    ) -> OrderGroup:
        group = OrderGroup(
            strategy_run_id=run_id,
            group_type=group_type,
            status=OrderGroupStatus.PLANNED,
        )
        self.db.add(group)
        self.db.commit()
        self.db.refresh(group)
        return group

    def update_status(
        self,
        group_id: uuid.UUID,
        status: OrderGroupStatus,
        failure_reason: str | None = None,
    ) -> OrderGroup | None:
        group = self.get_by_id(group_id)
        if group:
            group.status = status
            if failure_reason:
                group.failure_reason = failure_reason
            if status in [OrderGroupStatus.COMPLETED, OrderGroupStatus.FAILED]:
                group.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(group)
        return group

    def increment_retry(self, group_id: uuid.UUID) -> OrderGroup | None:
        group = self.get_by_id(group_id)
        if group:
            group.retry_count += 1
            self.db.commit()
            self.db.refresh(group)
        return group

