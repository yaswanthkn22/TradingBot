from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.auth_controller import router as auth_router
from app.api.web_controller import router as web_router
from app.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Trading Bot", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(web_router)


@app.get("/")
def home():
    from fastapi.responses import RedirectResponse

    return RedirectResponse("/dashboard", status_code=303)

