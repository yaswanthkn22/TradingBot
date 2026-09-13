from fastapi import APIRouter, Request

from app.dependencies import CurrentUser, TemplateServiceDep

router = APIRouter(tags=["web"])


@router.get("/dashboard")
def dashboard(
    request: Request,
    current_user: CurrentUser,
    template_service: TemplateServiceDep,
):
    return template_service.render(
        request,
        "dashboard.html",
        {"user": current_user},
    )

