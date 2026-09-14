import uuid

from fastapi import APIRouter, HTTPException, status

from app.dependencies import CurrentUser, PnlServiceDep, PositionServiceDep, StrategyRunServiceDep

router = APIRouter(tags=["monitoring"])


@router.get("/api/strategy-runs/{run_id}/orders")
@router.get("/strategy-runs/{run_id}/orders")
def get_orders(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    result = []
    for group in run.order_groups:
        for o in group.orders:
            result.append({
                "id": o.id,
                "order_group_id": o.order_group_id,
                "broker_order_id": o.broker_order_id,
                "operation": o.operation.value,
                "transaction_type": o.transaction_type.value,
                "requested_quantity": o.requested_quantity,
                "filled_quantity": o.filled_quantity,
                "average_fill_price": o.average_fill_price,
                "status": o.status.value,
                "submitted_at": o.submitted_at,
            })
    return result


@router.get("/api/strategy-runs/{run_id}/positions")
@router.get("/strategy-runs/{run_id}/positions")
def get_positions(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    position_service: PositionServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    open_legs = position_service.get_open_legs(run.id)
    return [
        {
            "id": l.id,
            "tradingsymbol": l.tradingsymbol,
            "leg_type": l.leg_type.value,
            "current_quantity": l.current_quantity,
            "entry_reference_price": l.entry_reference_price,
            "status": l.status.value,
            "opened_at": l.opened_at,
        }
        for l in open_legs
    ]


@router.get("/api/strategy-runs/{run_id}/legs")
@router.get("/strategy-runs/{run_id}/legs")
def get_legs(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    position_service: PositionServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    short_legs = position_service.get_short_legs(run.id)
    return [
        {
            "id": l.id,
            "tradingsymbol": l.tradingsymbol,
            "strike": l.strike,
            "option_type": l.option_type.value,
            "current_quantity": l.current_quantity,
            "entry_reference_price": l.entry_reference_price,
        }
        for l in short_legs
    ]


@router.get("/api/strategy-runs/{run_id}/hedges")
@router.get("/strategy-runs/{run_id}/hedges")
def get_hedges(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    position_service: PositionServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    hedge_legs = position_service.get_hedge_legs(run.id)
    return [
        {
            "id": l.id,
            "tradingsymbol": l.tradingsymbol,
            "strike": l.strike,
            "option_type": l.option_type.value,
            "current_quantity": l.current_quantity,
            "entry_reference_price": l.entry_reference_price,
        }
        for l in hedge_legs
    ]


@router.get("/api/strategy-runs/{run_id}/pnl")
@router.get("/strategy-runs/{run_id}/pnl")
def get_pnl(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    pnl_service: PnlServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    latest_snapshot = pnl_service.pnl_snapshots.get_latest(run.id)
    if not latest_snapshot:
        return {
            "combined_premium": 0.0,
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "net_pnl": 0.0,
            "profit_points": 0.0,
            "max_profit_points": 0.0,
            "trailing_floor_points": -25.0,
            "trailing_active": False,
        }
    return {
        "combined_premium": latest_snapshot.combined_premium,
        "realized_pnl": latest_snapshot.realized_pnl,
        "unrealized_pnl": latest_snapshot.unrealized_pnl,
        "net_pnl": latest_snapshot.net_pnl,
        "profit_points": latest_snapshot.profit_points if hasattr(latest_snapshot, "profit_points") else (latest_snapshot.net_pnl / 50.0 if latest_snapshot.net_pnl else 0.0),
        "max_profit_points": latest_snapshot.max_profit_points,
        "trailing_floor_points": latest_snapshot.trailing_floor_points,
        "trailing_active": latest_snapshot.trailing_active,
        "captured_at": latest_snapshot.captured_at,
    }


@router.get("/api/strategy-runs/{run_id}/summary")
@router.get("/strategy-runs/{run_id}/summary")
def get_summary(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
    position_service: PositionServiceDep,
    pnl_service: PnlServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    open_legs = position_service.get_open_legs(run.id)
    latest_snapshot = pnl_service.pnl_snapshots.get_latest(run.id)
    return {
        "run_id": run.id,
        "strategy_code": run.strategy_code,
        "mode": run.mode.value,
        "status": run.status.value,
        "open_legs_count": len(open_legs),
        "order_groups_count": len(run.order_groups),
        "net_pnl": latest_snapshot.net_pnl if latest_snapshot else 0.0,
    }


@router.get("/api/strategy-runs/{run_id}/events")
@router.get("/strategy-runs/{run_id}/events")
def get_events(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    run = run_service.get_run(run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")

    events = run_service.events.list_by_run_id(run.id, limit=50)
    return [
        {
            "id": e.id,
            "action_reason": e.action_reason.value,
            "severity": e.severity.value,
            "message": e.message,
            "occurred_at": e.occurred_at,
        }
        for e in events
    ]


@router.get("/api/strategy-runs/{run_id}/logs")
@router.get("/strategy-runs/{run_id}/logs")
def get_logs(
    run_id: uuid.UUID,
    current_user: CurrentUser,
    run_service: StrategyRunServiceDep,
):
    return get_events(run_id, current_user, run_service)
