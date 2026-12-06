from fastapi import FastAPI

from . import admin, auth, catalog, orders, references

app = FastAPI(title="Дом пионов", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(catalog.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
app.include_router(references.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


from .extensions.router import router as extensions_router

app.include_router(extensions_router, prefix="/api/v1")


@app.get("/api/ready")
def ready():
    from sqlalchemy import text

    from .db import engine

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


from .extensions.telegram import telegram_router

app.include_router(telegram_router, prefix="/api/v1")
from .media import router as media_router

app.include_router(media_router, prefix="/api/v1")
from .social import router as social_router

app.include_router(social_router, prefix="/api/v1")
from .recommendations import router as recommendations_router

app.include_router(recommendations_router, prefix="/api/v1")
from .notification_preferences import router as notification_preferences_router

app.include_router(notification_preferences_router, prefix="/api/v1")

from .planning import router as planning_router

app.include_router(planning_router, prefix="/api/v1")


from .extensions.archive import router as archive_router
from .extensions.report_runs import router as report_runs_router

app.include_router(archive_router, prefix="/api/v1")
app.include_router(report_runs_router, prefix="/api/v1")
