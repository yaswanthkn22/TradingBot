from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.strategy_configuration_template import StrategyConfigurationTemplate


class StrategyConfigurationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, template_id: uuid.UUID) -> StrategyConfigurationTemplate | None:
        return self.db.get(StrategyConfigurationTemplate, template_id)

    def list_by_user_id(self, user_id: uuid.UUID) -> list[StrategyConfigurationTemplate]:
        stmt = (
            select(StrategyConfigurationTemplate)
            .where(StrategyConfigurationTemplate.user_id == user_id)
            .order_by(StrategyConfigurationTemplate.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        user_id: uuid.UUID,
        strategy_code: str,
        name: str,
        parameters: dict[str, Any],
    ) -> StrategyConfigurationTemplate:
        template = StrategyConfigurationTemplate(
            user_id=user_id,
            strategy_code=strategy_code,
            name=name,
            parameters=parameters,
        )
        self.db.add(template)
        self.db.commit()
        self.db.refresh(template)
        return template

    def update(
        self,
        template_id: uuid.UUID,
        name: str | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> StrategyConfigurationTemplate | None:
        template = self.get_by_id(template_id)
        if template:
            if name is not None:
                template.name = name
            if parameters is not None:
                template.parameters = parameters
            self.db.commit()
            self.db.refresh(template)
        return template

    def delete(self, template_id: uuid.UUID) -> bool:
        template = self.get_by_id(template_id)
        if template:
            self.db.delete(template)
            self.db.commit()
            return True
        return False

