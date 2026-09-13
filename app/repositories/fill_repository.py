from datetime import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import FillSource
from app.models.fill import Fill


class FillRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, fill_id: uuid.UUID) -> Fill | None:
        return self.db.get(Fill, fill_id)

    def get_fills_for_order(self, order_id: uuid.UUID) -> list[Fill]:
        stmt = select(Fill).where(Fill.order_id == order_id).order_by(Fill.filled_at.asc())
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        order_id: uuid.UUID,
        quantity: int,
        price: float,
        source: FillSource = FillSource.SIMULATED,
        broker_trade_id: str | None = None,
        quote_timestamp: datetime | None = None,
    ) -> Fill:
        fill = Fill(
            order_id=order_id,
            quantity=quantity,
            price=price,
            source=source,
            broker_trade_id=broker_trade_id,
            quote_timestamp=quote_timestamp,
        )
        self.db.add(fill)
        self.db.commit()
        self.db.refresh(fill)
        return fill

