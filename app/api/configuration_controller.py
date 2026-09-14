import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from app.dependencies import ConfigurationServiceDep, CurrentUser
from app.schemas.strategy import (
    TemplateCreateRequest,
    TemplateResponse,
    TemplateUpdateRequest,
)

router = APIRouter(tags=["configurations"])


@router.get("/api/strategy-configurations", response_model=list[TemplateResponse])
@router.get("/strategy-configurations", response_model=list[TemplateResponse])
def list_configurations(
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
):
    return config_service.list_templates(current_user.id)


@router.post("/api/strategy-configurations", response_model=TemplateResponse)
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


@router.get("/api/strategy-configurations/{template_id}", response_model=TemplateResponse)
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


@router.patch("/api/strategy-configurations/{template_id}", response_model=TemplateResponse)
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


@router.delete("/api/strategy-configurations/{template_id}")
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


@router.post("/api/strategy-configurations/{template_id}/validate")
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
