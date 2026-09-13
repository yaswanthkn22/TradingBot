from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import ValidationError

from app.config import get_settings
from app.dependencies import (
    AuthenticationServiceDep,
    CurrentUser,
    TemplateServiceDep,
    UserServiceDep,
)
from app.schemas.auth import LoginRequest, RegistrationRequest
from app.schemas.user import UserResponse
from app.services.authentication_service import (
    InactiveUserError,
    InvalidCredentialsError,
)
from app.services.user_service import EmailAlreadyRegisteredError


router = APIRouter(prefix="/auth", tags=["authentication"])


def render_error(
    template_service,
    request: Request,
    template_name: str,
    message: str,
    status_code: int,
):
    return template_service.render(
        request,
        template_name,
        {"error": message},
        status_code=status_code,
    )


def set_auth_cookie(response, token: str):
    settings = get_settings()
    response.set_cookie(
        settings.auth_cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
        max_age=settings.access_token_expire_minutes * 60,
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, template_service: TemplateServiceDep):
    return template_service.render(request, "login.html")


@router.post("/login")
def login(
    request: Request,
    authentication_service: AuthenticationServiceDep,
    template_service: TemplateServiceDep,
    email: str = Form(...),
    password: str = Form(...),
):
    try:
        user = authentication_service.authenticate(
            LoginRequest(email=email.strip(), password=password)
        )
    except ValidationError:
        return render_error(
            template_service,
            request,
            "login.html",
            "Enter a valid email and password.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    except (InvalidCredentialsError, InactiveUserError):
        return render_error(
            template_service,
            request,
            "login.html",
            "Invalid or inactive account.",
            status.HTTP_401_UNAUTHORIZED,
        )

    response = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    set_auth_cookie(response, authentication_service.issue_access_token(user.id))
    return response


@router.post("/login/json")
def login_json(
    request: LoginRequest,
    authentication_service: AuthenticationServiceDep,
):
    try:
        user = authentication_service.authenticate(request)
    except (InvalidCredentialsError, InactiveUserError):
        return JSONResponse({"detail": "Invalid or inactive account."}, status_code=401)

    response = JSONResponse(
        {"user": UserResponse.model_validate(user).model_dump(mode="json")}
    )
    set_auth_cookie(response, authentication_service.issue_access_token(user.id))
    return response


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, template_service: TemplateServiceDep):
    return template_service.render(request, "register.html")


@router.post("/register")
def register(
    request: Request,
    user_service: UserServiceDep,
    template_service: TemplateServiceDep,
    email: str = Form(...),
    password: str = Form(...),
):
    try:
        user_service.create_user(
            RegistrationRequest(email=email.strip(), password=password)
        )
    except ValidationError:
        return render_error(
            template_service,
            request,
            "register.html",
            "Use a valid email and a password of at least 8 characters.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    except EmailAlreadyRegisteredError:
        return render_error(
            template_service,
            request,
            "register.html",
            "That email is already registered.",
            status.HTTP_409_CONFLICT,
        )

    return RedirectResponse("/auth/login", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
def logout():
    settings = get_settings()
    response = RedirectResponse("/auth/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(settings.auth_cookie_name)
    return response


@router.get("/me", response_model=UserResponse)
def me(current_user: CurrentUser):
    return current_user

