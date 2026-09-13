from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.dependencies import BrokerConnectionServiceDep, CurrentUser, TemplateServiceDep
from app.domain.enums import BrokerCode, BrokerStatus, TokenStatus
from app.schemas.broker import BrokerStatusResponse, SaveCredentialsRequest

router = APIRouter(prefix="/broker", tags=["broker"])


def _build_status_response(conn) -> BrokerStatusResponse:
    if not conn:
        return BrokerStatusResponse(
            broker_code=BrokerCode.ZERODHA,
            broker_user_id="",
            token_status=TokenStatus.EXPIRED,
            broker_status=BrokerStatus.UNAVAILABLE,
            ready_to_trade=False,
        )
    ready = (
        conn.token_status == TokenStatus.VALID
        and conn.broker_status == BrokerStatus.CONNECTED
    )
    return BrokerStatusResponse(
        id=conn.id,
        broker_code=conn.broker_code,
        broker_user_id=conn.broker_user_id,
        token_status=conn.token_status,
        broker_status=conn.broker_status,
        token_expires_at=conn.token_expires_at,
        last_validated_at=conn.last_validated_at,
        ready_to_trade=ready,
    )


@router.get("", response_class=HTMLResponse)
def broker_page(
    request: Request,
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
    template_service: TemplateServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    status_data = _build_status_response(conn)
    return template_service.render(
        request,
        "broker.html",
        {
            "user": current_user,
            "connection": conn,
            "status": status_data,
        },
    )


@router.get("/status", response_model=BrokerStatusResponse)
def get_broker_status(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    return _build_status_response(conn)


@router.post("/save-credentials")
def save_credentials(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
    broker_user_id: str = Form(...),
    api_key: str = Form(...),
    api_secret: str = Form(...),
):
    broker_service.save_or_update_connection(
        user_id=current_user.id,
        broker_user_id=broker_user_id,
        api_key=api_key,
        api_secret=api_secret,
        broker_code=BrokerCode.ZERODHA,
    )
    return RedirectResponse("/broker", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/login-url")
def get_login_url(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    if not conn:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configure broker API credentials first.",
        )
    try:
        url = broker_service.get_login_url(conn.id)
        return {"login_url": url}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate login URL: {exc}",
        )


@router.get("/callback")
def broker_callback(
    request: Request,
    broker_service: BrokerConnectionServiceDep,
    current_user: CurrentUser,
    request_token: str | None = None,
    action: str | None = None,
    status_param: str | None = None,
):
    if not request_token:
        return RedirectResponse("/broker?error=missing_token", status_code=status.HTTP_303_SEE_OTHER)

    conn = broker_service.get_primary_connection(current_user.id)
    if not conn:
        return RedirectResponse("/broker?error=no_connection", status_code=status.HTTP_303_SEE_OTHER)

    try:
        broker_service.complete_token_exchange(conn.id, request_token)
        return RedirectResponse("/broker?connected=1", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as exc:
        return RedirectResponse(f"/broker?error={exc}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/validate")
def validate_broker(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    if not conn:
        return JSONResponse({"is_valid": False, "detail": "No connection found"}, status_code=400)

    is_valid = broker_service.validate_connection(conn.id)
    return {"is_valid": is_valid, "status": _build_status_response(conn).model_dump(mode="json")}


@router.post("/disconnect")
def disconnect_broker(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    if conn:
        broker_service.disconnect(conn.id)
    return RedirectResponse("/broker", status_code=status.HTTP_303_SEE_OTHER)

