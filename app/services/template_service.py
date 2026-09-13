from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.responses import Response


class TemplateService:
    def __init__(self):
        template_directory = Path(__file__).resolve().parents[1] / "templates"
        self.templates = Jinja2Templates(directory=template_directory)

    def render(
        self,
        request: Request,
        template_name: str,
        context: dict[str, Any] | None = None,
        status_code: int = 200,
    ) -> Response:
        return self.templates.TemplateResponse(
            request=request,
            name=template_name,
            context=context or {},
            status_code=status_code,
        )

