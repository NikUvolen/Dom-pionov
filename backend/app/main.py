import asyncio
import os
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from sqlalchemy import text

from . import auth, daily, telegram
from .db import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = (
        asyncio.create_task(telegram.polling())
        if os.getenv("TELEGRAM_POLLING", "false").lower() == "true"
        else None
    )
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title="Дом пионов",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(telegram.router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/ready")
def ready():
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok"}


from . import admin, catalog, orders

app.include_router(catalog.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")
app.include_router(admin.media_router, prefix="/api/v1")
app.include_router(daily.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
from . import reports

app.include_router(reports.router, prefix="/api/v1")


from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError


@app.exception_handler(RequestValidationError)
@app.exception_handler(DataError)
@app.exception_handler(IntegrityError)
async def invalid_input(request, exc):
    return JSONResponse(
        status_code=422,
        content={"detail": "Проверьте заполнение полей, даты и количество"},
    )
