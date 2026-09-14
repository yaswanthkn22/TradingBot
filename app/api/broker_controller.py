from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse

from app.dependencies import BrokerConnectionServiceDep, CurrentUser
from app.domain.enums import BrokerCode, BrokerStatus, TokenStatus
from app.schemas.broker import BrokerStatusResponse, SaveCredentialsRequest

router = APIRouter(tags=["broker"])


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


@router.get("/api/broker/status", response_model=BrokerStatusResponse)
@router.get("/broker/status", response_model=BrokerStatusResponse)
def get_broker_status(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    return _build_status_response(conn)


@router.post("/api/broker/credentials", response_model=BrokerStatusResponse)
@router.post("/broker/save-credentials")
async def save_credentials(
    request: Request,
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    content_type = request.headers.get("content-type", "")
    is_json = "application/json" in content_type

    if is_json:
        body = await request.json()
        broker_user_id = body.get("broker_user_id", "").strip()
        api_key = body.get("api_key", "").strip()
        api_secret = body.get("api_secret", "").strip()
    else:
        form = await request.form()
        broker_user_id = str(form.get("broker_user_id", "")).strip()
        api_key = str(form.get("api_key", "")).strip()
        api_secret = str(form.get("api_secret", "")).strip()

    if not broker_user_id or not api_key or not api_secret:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="broker_user_id, api_key, and api_secret are all required.",
        )

    conn = broker_service.save_or_update_connection(
        user_id=current_user.id,
        broker_user_id=broker_user_id,
        api_key=api_key,
        api_secret=api_secret,
        broker_code=BrokerCode.ZERODHA,
    )

    status_resp = _build_status_response(conn)
    if is_json or "application/json" in request.headers.get("accept", ""):
        return status_resp

    return RedirectResponse("/broker", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/api/broker/login-url")
@router.get("/broker/login-url")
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


@router.get("/broker/callback")
def broker_callback(
    request: Request,
    broker_service: BrokerConnectionServiceDep,
    current_user: CurrentUser,
    request_token: str | None = None,
    action: str | None = None,
    status_param: str | None = None,
):
    if not request_token:
        return RedirectResponse("/?broker_error=missing_token", status_code=status.HTTP_303_SEE_OTHER)

    conn = broker_service.get_primary_connection(current_user.id)
    if not conn:
        return RedirectResponse("/?broker_error=no_connection", status_code=status.HTTP_303_SEE_OTHER)

    try:
        broker_service.complete_token_exchange(conn.id, request_token)
        return RedirectResponse("/?broker_connected=1", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as exc:
        return RedirectResponse(f"/?broker_error={exc}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api/broker/validate")
@router.post("/broker/validate")
def validate_broker(
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    if not conn:
        return JSONResponse({"is_valid": False, "detail": "No connection found"}, status_code=400)

    is_valid = broker_service.validate_connection(conn.id)
    return {"is_valid": is_valid, "status": _build_status_response(conn).model_dump(mode="json")}


@router.post("/api/broker/disconnect")
@router.post("/broker/disconnect")
def disconnect_broker(
    request: Request,
    current_user: CurrentUser,
    broker_service: BrokerConnectionServiceDep,
):
    conn = broker_service.get_primary_connection(current_user.id)
    if conn:
        broker_service.disconnect(conn.id)

    is_json = (
        "application/json" in request.headers.get("content-type", "")
        or "application/json" in request.headers.get("accept", "")
    )
    if is_json:
        return {"status": "disconnected"}

    return RedirectResponse("/broker", status_code=status.HTTP_303_SEE_OTHER)
