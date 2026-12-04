from fastapi import FastAPI

from app.api.validation_errors import register_validation_error_handler
from app.bootstrap.lifespan import lifespan
from app.bootstrap.router import api_router


def create_app() -> FastAPI:
    app = FastAPI(title="DayWeave API", version="0.1.0", lifespan=lifespan)
    register_validation_error_handler(app)
    app.router.include_router(api_router, prefix="/api/v1")
    return app
