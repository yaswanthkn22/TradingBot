from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.dependencies import (
    AuthenticationServiceDep,
    CurrentUser,
    UserServiceDep,
)
from app.schemas.auth import LoginRequest, RegistrationRequest
from app.schemas.user import UserResponse
from app.services.authentication_service import (
    InactiveUserError,
    InvalidCredentialsError,
)
from app.services.user_service import EmailAlreadyRegisteredError

router = APIRouter(tags=["authentication"])


def set_auth_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.auth_cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
        max_age=settings.access_token_expire_minutes * 60,
    )


@router.post("/api/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegistrationRequest,
    user_service: UserServiceDep,
):
    try:
        user = user_service.create_user(request)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That email is already registered.")

    return UserResponse.model_validate(user)


@router.post("/api/auth/login")
async def login(
    request: LoginRequest,
    authentication_service: AuthenticationServiceDep,
):
    try:
        user = authentication_service.authenticate(request)
    except (InvalidCredentialsError, InactiveUserError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or inactive account.")

    token = authentication_service.issue_access_token(user.id)
    user_data = UserResponse.model_validate(user).model_dump(mode="json")

    res = JSONResponse({"user": user_data, "access_token": token})
    set_auth_cookie(res, token)
    return res


@router.post("/api/auth/logout")
def logout():
    settings = get_settings()
    res = JSONResponse({"status": "logged_out"})
    res.delete_cookie(settings.auth_cookie_name)
    return res


@router.get("/api/auth/me", response_model=UserResponse)
def me(current_user: CurrentUser):
    return current_user
