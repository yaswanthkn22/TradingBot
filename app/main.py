from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.auth_controller import router as auth_router
from app.api.broker_controller import router as broker_router
from app.api.configuration_controller import router as configuration_router
from app.api.monitoring_controller import router as monitoring_router
from app.api.strategy_controller import router as strategy_router
from app.api.strategy_run_controller import router as strategy_run_router
from app.api.web_controller import router as web_router
from app.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Trading Bot REST API", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(broker_router)
app.include_router(strategy_router)
app.include_router(configuration_router)
app.include_router(strategy_run_router)
app.include_router(monitoring_router)
app.include_router(web_router)

static_dir = Path(__file__).resolve().parent / "static"
if static_dir.exists():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
