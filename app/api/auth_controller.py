from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError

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
@router.post("/auth/register")
async def register(
    request: Request,
    user_service: UserServiceDep,
):
    content_type = request.headers.get("content-type", "")
    is_json = "application/json" in content_type

    if is_json:
        body = await request.json()
        email = body.get("email", "").strip()
        password = body.get("password", "")
    else:
        form = await request.form()
        email = str(form.get("email", "")).strip()
        password = str(form.get("password", ""))

    try:
        req_obj = RegistrationRequest(email=email, password=password)
        user = user_service.create_user(req_obj)
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except EmailAlreadyRegisteredError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That email is already registered.")

    user_resp = UserResponse.model_validate(user)
    if is_json or "application/json" in request.headers.get("accept", ""):
        return user_resp

    return RedirectResponse("/auth/login", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api/auth/login")
@router.post("/auth/login")
async def login(
    request: Request,
    response: Response,
    authentication_service: AuthenticationServiceDep,
):
    content_type = request.headers.get("content-type", "")
    is_json = "application/json" in content_type

    if is_json:
        body = await request.json()
        email = body.get("email", "").strip()
        password = body.get("password", "")
    else:
        form = await request.form()
        email = str(form.get("email", "")).strip()
        password = str(form.get("password", ""))

    try:
        login_obj = LoginRequest(email=email, password=password)
        user = authentication_service.authenticate(login_obj)
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except (InvalidCredentialsError, InactiveUserError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or inactive account.")

    token = authentication_service.issue_access_token(user.id)
    user_data = UserResponse.model_validate(user).model_dump(mode="json")

    if is_json or "application/json" in request.headers.get("accept", ""):
        res = JSONResponse({"user": user_data, "access_token": token})
        set_auth_cookie(res, token)
        return res

    res = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    set_auth_cookie(res, token)
    return res


@router.post("/api/auth/logout")
@router.post("/auth/logout")
def logout(request: Request):
    settings = get_settings()
    is_json = (
        "application/json" in request.headers.get("content-type", "")
        or "application/json" in request.headers.get("accept", "")
    )
    if is_json:
        res = JSONResponse({"status": "logged_out"})
    else:
        res = RedirectResponse("/auth/login", status_code=status.HTTP_303_SEE_OTHER)

    res.delete_cookie(settings.auth_cookie_name)
    return res


@router.get("/api/auth/me", response_model=UserResponse)
@router.get("/auth/me", response_model=UserResponse)
def me(current_user: CurrentUser):
    return current_user
