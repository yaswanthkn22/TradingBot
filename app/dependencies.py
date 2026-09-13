from typing import TYPE_CHECKING, Annotated

if TYPE_CHECKING:
    from app.services.broker_connection_service import BrokerConnectionService
    from app.services.configuration_service import ConfigurationService
    from app.services.pnl_service import PnlService
    from app.services.position_service import PositionService
    from app.services.strategy_run_service import StrategyRunService

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.config import get_settings
from app.security import decode_access_token
from app.services.authentication_service import AuthenticationService
from app.services.template_service import TemplateService
from app.services.user_service import UserService


DbSession = Annotated[Session, Depends(get_db)]


def get_template_service() -> TemplateService:
    return TemplateService()


def get_user_service(db: DbSession) -> UserService:
    return UserService(db)


def get_authentication_service(db: DbSession) -> AuthenticationService:
    return AuthenticationService(db)


def get_broker_connection_service(db: DbSession) -> "BrokerConnectionService":
    from app.services.broker_connection_service import BrokerConnectionService

    return BrokerConnectionService(db)


def get_configuration_service(db: DbSession) -> "ConfigurationService":
    from app.services.configuration_service import ConfigurationService

    return ConfigurationService(db)


def get_strategy_run_service(db: DbSession) -> "StrategyRunService":
    from app.services.strategy_run_service import StrategyRunService

    return StrategyRunService(db)


def get_position_service(db: DbSession) -> "PositionService":
    from app.services.position_service import PositionService

    return PositionService(db)


def get_pnl_service(db: DbSession) -> "PnlService":
    from app.services.pnl_service import PnlService

    return PnlService(db)


TemplateServiceDep = Annotated[TemplateService, Depends(get_template_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
AuthenticationServiceDep = Annotated[
    AuthenticationService,
    Depends(get_authentication_service),
]
BrokerConnectionServiceDep = Annotated[
    "BrokerConnectionService",
    Depends(get_broker_connection_service),
]
ConfigurationServiceDep = Annotated[
    "ConfigurationService",
    Depends(get_configuration_service),
]
StrategyRunServiceDep = Annotated[
    "StrategyRunService",
    Depends(get_strategy_run_service),
]
PositionServiceDep = Annotated[
    "PositionService",
    Depends(get_position_service),
]
PnlServiceDep = Annotated[
    "PnlService",
    Depends(get_pnl_service),
]


def get_current_user(request: Request, user_service: UserServiceDep) -> User:
    settings = get_settings()
    token = request.cookies.get(settings.auth_cookie_name)
    user_id = decode_access_token(token) if token else None
    user = user_service.get_by_id(user_id) if user_id else None

    if not user or user.status.value != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
