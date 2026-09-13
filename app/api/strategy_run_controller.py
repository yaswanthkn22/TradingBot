import uuid
from typing import Any

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.dependencies import (
    CurrentUser,
    PnlServiceDep,
    PositionServiceDep,
    StrategyRunServiceDep,
    TemplateServiceDep,
)
from app.domain.enums import ActionReason, LegType, RunMode
from app.schemas.run import CreateRunRequest, RunDetailResponse, RunResponse

router = APIRouter(prefix="/strategy-runs", tags=["strategy-runs"])


@router.get("", response_class=HTMLResponse)
def list_runs_page(
    request: Request,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    template_service: TemplateServiceDep,
):
    runs = run_service.list_user_runs(current_user.id)
    return template_service.render(
        request,
        "runs.html",
        {
            "user": current_user,
            "runs": runs,
        },
    )


@router.get("/api", response_model=list[RunResponse])
def list_runs_api(
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    return run_service.list_user_runs(current_user.id)


@router.post("", response_model=RunResponse)
def create_run(
    request: Request,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    template_id: str = Form(None),
):
    # Support both Form submission and JSON body
    t_id = None
    if template_id:
        t_id = uuid.UUID(template_id)
    else:
        try:
            body = request.json()
            if "template_id" in body:
                t_id = uuid.UUID(body["template_id"])
        except Exception:
            pass

    if not t_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="template_id is required"
        )

    try:
        run = run_service.create_draft(user_id=current_user.id, template_id=t_id)
        if "application/json" in request.headers.get("accept", ""):
            return run
        return RedirectResponse(f"/strategy-runs/{run.id}/view", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        )


@router.get("/{run_id}/view", response_class=HTMLResponse)
def view_run_page(
    run_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    position_service: PositionServiceDep,
    pnl_service: PnlServiceDep,
    template_service: TemplateServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        return RedirectResponse("/strategy-runs", status_code=status.HTTP_303_SEE_OTHER)

    open_legs = position_service.get_open_legs(run.id)
    all_legs = position_service.get_all_legs(run.id)
    events = run_service.events.list_by_run_id(run.id, limit=30)
    orders = run_service.orders.get_orders_for_group(run.order_groups[-1].id) if run.order_groups else []

    # Calculate latest PnL data
    quotes_map = {leg.tradingsymbol: leg.entry_reference_price or 50.0 for leg in all_legs}
    short_ce = next((l for l in all_legs if l.leg_type == LegType.SHORT_CE), None)
    short_pe = next((l for l in all_legs if l.leg_type == LegType.SHORT_PE), None)
    init_prem = ((short_ce.entry_reference_price or 0.0) if short_ce else 0.0) + (
        (short_pe.entry_reference_price or 0.0) if short_pe else 0.0
    )

    target_pts = 50.0
    trail_act = 40.0
    trail_lock = 80.0
    if run.snapshot:
        target_pts = run.snapshot.parameters.get("target_points", 50.0)
        trail_act = run.snapshot.parameters.get("trailing_activation_points", target_pts * 0.80)
        trail_lock = run.snapshot.parameters.get("trailing_lock_percentage", 80.0)

    pnl_data = pnl_service.calculate_pnl(
        run.id,
        quotes_map,
        initial_combined_premium=init_prem,
        trailing_activation_points=trail_act,
        trailing_lock_percentage=trail_lock,
    )

    return template_service.render(
        request,
        "run_detail.html",
        {
            "user": current_user,
            "run": run,
            "open_legs": open_legs,
            "all_legs": all_legs,
            "events": events,
            "orders": orders,
            "pnl": pnl_data,
        },
    )


@router.get("/{run_id}", response_model=RunResponse)
def get_run_api(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Run not found"
        )
    return run


@router.post("/{run_id}/start")
def start_run(
    run_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Run not found"
        )
    try:
        updated_run = run_service.start(run.id)
        if "application/json" in request.headers.get("accept", ""):
            return {"status": updated_run.status.value, "started_at": updated_run.started_at}
        return RedirectResponse(f"/strategy-runs/{run.id}/view", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as exc:
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse({"error": str(exc)}, status_code=400)
        return RedirectResponse(f"/strategy-runs/{run.id}/view?error={exc}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{run_id}/exit")
def exit_run(
    run_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Run not found"
        )
    try:
        updated_run = run_service.request_exit(run.id, reason=ActionReason.MANUAL_EXIT)
        if "application/json" in request.headers.get("accept", ""):
            return {"status": updated_run.status.value, "ended_at": updated_run.ended_at}
        return RedirectResponse(f"/strategy-runs/{run.id}/view", status_code=status.HTTP_303_SEE_OTHER)
    except Exception as exc:
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse({"error": str(exc)}, status_code=400)
        return RedirectResponse(f"/strategy-runs/{run.id}/view?error={exc}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{run_id}/status")
def get_run_status(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")
    return {
        "status": run.status.value,
        "started_at": run.started_at,
        "ended_at": run.ended_at,
        "start_failure_reason": run.start_failure_reason,
        "exit_reason": run.exit_reason,
    }


@router.get("/{run_id}/configuration")
def get_run_configuration(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")
    if not run.snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return run.snapshot.parameters

