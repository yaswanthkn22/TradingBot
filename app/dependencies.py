from typing import Annotated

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


TemplateServiceDep = Annotated[TemplateService, Depends(get_template_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
AuthenticationServiceDep = Annotated[
    AuthenticationService,
    Depends(get_authentication_service),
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
