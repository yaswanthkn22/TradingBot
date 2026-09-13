from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse

from app.database import SessionLocal
from app.dependencies import ConfigurationServiceDep, CurrentUser, TemplateServiceDep
from app.repositories.strategy_repository import StrategyRepository
from app.schemas.strategy import StrategyDefinitionResponse

router = APIRouter(tags=["strategies"])


@router.get("/strategies", response_class=HTMLResponse)
def strategies_page(
    request: Request,
    current_user: CurrentUser,
    config_service: ConfigurationServiceDep,
    template_service: TemplateServiceDep,
):
    with SessionLocal() as db:
        repo = StrategyRepository(db)
        strategies = repo.list_all(active_only=True)

    templates = config_service.list_templates(current_user.id)
    return template_service.render(
        request,
        "strategies.html",
        {
            "user": current_user,
            "strategies": strategies,
            "templates": templates,
        },
    )


@router.get("/api/strategies", response_model=list[StrategyDefinitionResponse])
def list_strategies(current_user: CurrentUser):
    with SessionLocal() as db:
        repo = StrategyRepository(db)
        return repo.list_all(active_only=True)


@router.get("/api/strategies/{strategy_code}", response_model=StrategyDefinitionResponse)
def get_strategy(strategy_code: str, current_user: CurrentUser):
    with SessionLocal() as db:
        repo = StrategyRepository(db)
        strat = repo.get_by_code(strategy_code)
        if not strat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found"
            )
        return strat

