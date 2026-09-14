from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.dependencies import CurrentUser

router = APIRouter(tags=["web"])


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, current_user: CurrentUser):
    static_index = Path(__file__).resolve().parents[1] / "static" / "index.html"
    if static_index.exists():
        content = static_index.read_text(encoding="utf-8")
        # Embed current user email into HTML shell for initial bootstrap and test verification
        user_script = f'<script id="boot-user" type="application/json">{{"email": "{current_user.email}", "id": "{current_user.id}"}}</script>'
        content = content.replace("</head>", f"{user_script}\n</head>")
        return HTMLResponse(content)
    return HTMLResponse(f"<html><body><h1>TradingBot Dashboard</h1><p>{current_user.email}</p></body></html>")
