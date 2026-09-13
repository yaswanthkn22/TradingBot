from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.domain.strategies.strategy_factory import StrategyFactory
from app.models.strategy_configuration_template import StrategyConfigurationTemplate
from app.repositories.strategy_configuration_repository import StrategyConfigurationRepository
from app.repositories.strategy_repository import StrategyRepository


class ConfigurationService:
    def __init__(self, db: Session):
        self.db = db
        self.templates = StrategyConfigurationRepository(db)
        self.strategies = StrategyRepository(db)

    def validate_parameters(self, strategy_code: str, raw_params: dict[str, Any]) -> dict[str, Any]:
        strategy = StrategyFactory.get(strategy_code)
        validated_model = strategy.validate_configuration(raw_params)
        return validated_model.model_dump(mode="json")

    def create_template(
        self,
        user_id: uuid.UUID,
        strategy_code: str,
        name: str,
        parameters: dict[str, Any],
    ) -> StrategyConfigurationTemplate:
        strat = self.strategies.get_by_code(strategy_code)
        if not strat or not strat.active:
            raise ValueError(f"Strategy {strategy_code} does not exist or is inactive")

        validated_params = self.validate_parameters(strategy_code, parameters)
        return self.templates.create(
            user_id=user_id,
            strategy_code=strategy_code,
            name=name.strip(),
            parameters=validated_params,
        )

    def update_template(
        self,
        template_id: uuid.UUID,
        name: str | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> StrategyConfigurationTemplate | None:
        template = self.templates.get_by_id(template_id)
        if not template:
            return None

        validated_params = None
        if parameters is not None:
            validated_params = self.validate_parameters(template.strategy_code, parameters)

        return self.templates.update(
            template_id=template_id,
            name=name.strip() if name else None,
            parameters=validated_params,
        )

    def get_template(self, template_id: uuid.UUID) -> StrategyConfigurationTemplate | None:
        return self.templates.get_by_id(template_id)

    def list_templates(self, user_id: uuid.UUID) -> list[StrategyConfigurationTemplate]:
        return self.templates.list_by_user_id(user_id)

    def delete_template(self, template_id: uuid.UUID) -> bool:
        return self.templates.delete(template_id)

