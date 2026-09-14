import uuid

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.constants import (
    DEFAULT_FALLBACK_SPOT,
    DEFAULT_TARGET_POINTS,
    DEFAULT_TRAILING_ACTIVATION_PERCENTAGE,
    DEFAULT_TRAILING_ACTIVATION_POINTS,
    DEFAULT_TRAILING_LOCK_PERCENTAGE,
)
from app.dependencies import (
    CurrentUser,
    PnlServiceDep,
    PositionServiceDep,
    StrategyRunServiceDep,
)
from app.domain.enums import ActionReason, LegType
from app.schemas.run import CreateRunRequest, RunResponse

router = APIRouter(tags=["strategy-runs"])


@router.get("/api/strategy-runs", response_model=list[RunResponse])
@router.get("/strategy-runs", response_model=list[RunResponse])
def list_runs(
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    return run_service.list_user_runs(current_user.id)


@router.post("/api/strategy-runs", response_model=RunResponse)
@router.post("/strategy-runs", response_model=RunResponse)
async def create_run(
    request: Request,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    content_type = request.headers.get("content-type", "")
    t_id = None

    if "application/json" in content_type:
        try:
            body = await request.json()
            if "template_id" in body:
                t_id = uuid.UUID(str(body["template_id"]))
        except Exception:
            pass
    else:
        try:
            form = await request.form()
            form_val = form.get("template_id")
            if form_val:
                t_id = uuid.UUID(str(form_val))
        except Exception:
            pass

    if not t_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="template_id is required"
        )

    try:
        run = run_service.create_draft(user_id=current_user.id, template_id=t_id)
        return run
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        )


@router.get("/api/strategy-runs/{run_id}", response_model=RunResponse)
@router.get("/strategy-runs/{run_id}", response_model=RunResponse)
def get_run(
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


@router.post("/api/strategy-runs/{run_id}/start")
@router.post("/strategy-runs/{run_id}/start")
def start_run(
    run_id: uuid.UUID,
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
        return {
            "id": updated_run.id,
            "status": updated_run.status.value,
            "started_at": updated_run.started_at,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        )


@router.post("/api/strategy-runs/{run_id}/exit")
@router.post("/strategy-runs/{run_id}/exit")
def exit_run(
    run_id: uuid.UUID,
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
        return {
            "id": updated_run.id,
            "status": updated_run.status.value,
            "ended_at": updated_run.ended_at,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        )


@router.get("/api/strategy-runs/{run_id}/status")
@router.get("/strategy-runs/{run_id}/status")
def get_run_status(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")
    return {
        "id": run.id,
        "status": run.status.value,
        "mode": run.mode.value,
        "started_at": run.started_at,
        "ended_at": run.ended_at,
        "start_failure_reason": run.start_failure_reason,
        "exit_reason": run.exit_reason,
    }


@router.get("/api/strategy-runs/{run_id}/configuration")
@router.get("/strategy-runs/{run_id}/configuration")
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
    # The snapshot is immutable and remains available regardless of the run's
    # current status. Keep the parameters at the top level for compatibility
    # with existing clients, while also returning the frozen metadata and a
    # namespaced copy for the read-only configuration viewer.
    return {
        "run_id": run.id,
        "strategy_code": run.snapshot.strategy_code,
        "strategy_version": run.snapshot.strategy_version,
        "frozen_at": run.snapshot.frozen_at,
        "parameters": run.snapshot.parameters,
        **run.snapshot.parameters,
    }
