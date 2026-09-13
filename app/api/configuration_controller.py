import uuid
from typing import Any

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.dependencies import ConfigurationServiceDep, CurrentUser, TemplateServiceDep
from app.domain.strategies.schemas import PositionalStrangleParameters
from app.schemas.strategy import (
    TemplateCreateRequest,
    TemplateResponse,
    TemplateUpdateRequest,
)

router = APIRouter(tags=["configurations"])


@router.get("/strategy-configurations", response_model=list[TemplateResponse])
def list_configurations(
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    return config_service.list_templates(current_user.id)


@router.post("/strategy-configurations", response_model=TemplateResponse)
def create_configuration(
    request: TemplateCreateRequest,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    try:
        return config_service.create_template(
            user_id=current_user.id,
            strategy_code=request.strategy_code,
            name=request.name,
            parameters=request.parameters,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )


@router.get("/strategy-configurations/{template_id}", response_model=TemplateResponse)
def get_configuration(
    template_id: uuid.UUID,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    template = config_service.get_template(template_id)
    if not template or template.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Template not found"
        )
    return template


@router.patch("/strategy-configurations/{template_id}", response_model=TemplateResponse)
def update_configuration(
    template_id: uuid.UUID,
    request: TemplateUpdateRequest,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    template = config_service.get_template(template_id)
    if not template or template.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Template not found"
        )
    try:
        updated = config_service.update_template(
            template_id=template_id,
            name=request.name,
            parameters=request.parameters,
        )
        return updated
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )


@router.delete("/strategy-configurations/{template_id}")
def delete_configuration(
    template_id: uuid.UUID,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    template = config_service.get_template(template_id)
    if not template or template.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Template not found"
        )
    config_service.delete_template(template_id)
    return {"status": "deleted"}


@router.post("/strategy-configurations/{template_id}/validate")
def validate_configuration_endpoint(
    template_id: uuid.UUID,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    template = config_service.get_template(template_id)
    if not template or template.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Template not found"
        )
    try:
        validated = config_service.validate_parameters(
            template.strategy_code, template.parameters
        )
        return {"valid": True, "parameters": validated}
    except Exception as exc:
        return JSONResponse({"valid": False, "error": str(exc)}, status_code=422)


# UI Routes
@router.get("/strategies/templates/new", response_class=HTMLResponse)
def new_template_page(
    request: Request,
    current_user: CurrentUser,
    template_service: TemplateServiceDep,
):
    default_params = PositionalStrangleParameters()
    return template_service.render(
        request,
        "template_form.html",
        {
            "user": current_user,
            "template": None,
            "params": default_params.model_dump(),
        },
    )


@router.get("/strategies/templates/{template_id}/edit", response_class=HTMLResponse)
def edit_template_page(
    template_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
    template_service: TemplateServiceDep,
):
    template = config_service.get_template(template_id)
    if not template or template.user_id != current_user.id:
        return RedirectResponse("/strategies", status_code=status.HTTP_303_SEE_OTHER)

    return template_service.render(
        request,
        "template_form.html",
        {
            "user": current_user,
            "template": template,
            "params": template.parameters,
        },
    )


@router.post("/strategies/templates/save")
def save_template_form(
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
    template_id: str = Form(""),
    strategy_code: str = Form("NIFTY_POSITIONAL_STRANGLE"),
    name: str = Form(...),
    position_quantity: int = Form(...),
    strike_window_size: int = Form(40),
    target_points: float = Form(50.0),
    overall_stop_loss_points: float = Form(25.0),
    trailing_activation_points: float = Form(40.0),
    trailing_lock_percentage: float = Form(80.0),
    individual_leg_stop_loss_percentage: float = Form(50.0),
    imbalance_threshold: float = Form(40.0),
    maximum_rebalances: int = Form(5),
    order_retry_count: int = Form(3),
    ce_hedge_quantity: int = Form(...),
    pe_hedge_quantity: int = Form(...),
    live_or_paper_mode: str = Form("PAPER"),
):
    params_dict = {
        "underlying": "NIFTY",
        "expiry_rule": "FOLLOWING_TUESDAY",
        "entry_day": "WEDNESDAY",
        "entry_time": "09:30",
        "position_quantity": position_quantity,
        "strike_window_size": strike_window_size,
        "target_points": target_points,
        "overall_stop_loss_points": overall_stop_loss_points,
        "trailing_activation_points": trailing_activation_points,
        "trailing_lock_percentage": trailing_lock_percentage,
        "individual_leg_stop_loss_percentage": individual_leg_stop_loss_percentage,
        "imbalance_threshold": imbalance_threshold,
        "maximum_rebalances": maximum_rebalances,
        "order_retry_count": order_retry_count,
        "ce_hedge_quantity": ce_hedge_quantity,
        "pe_hedge_quantity": pe_hedge_quantity,
        "live_or_paper_mode": live_or_paper_mode,
    }

    if template_id and template_id.strip():
        config_service.update_template(
            template_id=uuid.UUID(template_id),
            name=name,
            parameters=params_dict,
        )
    else:
        config_service.create_template(
            user_id=current_user.id,
            strategy_code=strategy_code,
            name=name,
            parameters=params_dict,
        )

    return RedirectResponse("/strategies", status_code=status.HTTP_303_SEE_OTHER)

