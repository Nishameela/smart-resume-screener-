"""
Application entrypoint / app factory.

Route modules stay thin (see app/api/*) -- all business logic lives in
app/services, all persistence in app/repositories. This file wires
routers, CORS, and the global exception handler and nothing else.
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.core.config import settings
from app.core.database import Base, engine
from app.core.exceptions import AppError
from app import models  # noqa: F401  (registers ORM models on Base.metadata)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Smart Resume Screener API",
        description=(
            "Hybrid deterministic + LLM candidate-JD matching engine with "
            "evidence-based, requirement-level explanations."
        ),
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.on_event("startup")
    def on_startup() -> None:
        Base.metadata.create_all(bind=engine)

    app.include_router(health_router, prefix="/api")

    return app


app = create_app()
