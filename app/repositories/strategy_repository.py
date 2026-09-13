from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.strategy_definition import StrategyDefinition


class StrategyRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_code(self, code: str) -> StrategyDefinition | None:
        return self.db.get(StrategyDefinition, code)

    def list_all(self, active_only: bool = True) -> list[StrategyDefinition]:
        stmt = select(StrategyDefinition)
        if active_only:
            stmt = stmt.where(StrategyDefinition.active.is_(True))
        return list(self.db.scalars(stmt).all())

