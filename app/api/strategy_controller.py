from fastapi import APIRouter, HTTPException, status

from app.database import SessionLocal
from app.dependencies import CurrentUser
from app.repositories.strategy_repository import StrategyRepository
from app.schemas.strategy import StrategyDefinitionResponse

router = APIRouter(tags=["strategies"])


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
