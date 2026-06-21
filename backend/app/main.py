from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.db import initialize_database
from app.logging_utils import configure_logging
from app.routers.audits import router as audits_router
from app.routers.exports import router as exports_router
from app.routers.imports import router as imports_router
from app.routers.preload import router as preload_router
from app.routers.reviews import router as reviews_router
from app.services.queue import QueueManager

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.queue_manager = QueueManager(
        max_workers=settings.audit_queue_max_workers
    )
    initialize_database(settings)
    yield


app = FastAPI(title="QA 报告批量审查台", lifespan=lifespan)
app.include_router(audits_router)
app.include_router(exports_router)
app.include_router(imports_router)
app.include_router(preload_router)
app.include_router(reviews_router)


@app.get("/api/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}
