from contextlib import asynccontextmanager
import logging
import os
from time import perf_counter
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import OperationalError
from psycopg.errors import LockNotAvailable, QueryCanceled
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from .api import admin, auth, chat, documents, drive
from .config import Settings
from .db import initialize, verify_database

logger = logging.getLogger("uvicorn.error")


def create_app(settings=None, dsn=""):
    @asynccontextmanager
    async def lifespan(app):
        app.state.settings = settings or Settings.from_env()
        with (
            ConnectionPool(
                dsn, min_size=1, max_size=10, open=False,
                kwargs={"row_factory": dict_row, "prepare_threshold": None},
            ) as pool,
            httpx.Client(trust_env=False) as client,
        ):
            with pool.connection(timeout=15) as conn:
                if app.state.settings.migrate_on_start:
                    initialize(conn, app.state.settings)
                else:
                    verify_database(conn, app.state.settings)
            app.state.pool = pool
            app.state.http = client
            yield

    production = settings.production if settings else os.getenv("APP_MODE") == "production"
    app = FastAPI(
        title="Enterprise Knowledge Assistant", lifespan=lifespan,
        openapi_url=None if production else "/openapi.json",
    )
    for router in (auth.router, documents.router, chat.router, admin.router, drive.router):
        app.include_router(router, prefix="/api")

    @app.get("/api/health")
    def health(request: Request):
        with request.app.state.pool.connection(timeout=2) as conn, conn.transaction():
            conn.execute("SET LOCAL statement_timeout = '2s'")
            conn.execute("SELECT 1")
        return {"status": "ready"}

    @app.get("/api/live")
    def live():
        return {"status": "online"}

    @app.middleware("http")
    async def protect_api_cache(request: Request, call_next):
        request_id = str(uuid4())
        started = perf_counter()
        try:
            response = await call_next(request)
        except (OperationalError, PoolTimeout, LockNotAvailable, QueryCanceled):
            response = JSONResponse(
                {"detail": "The service is temporarily busy. Try again shortly."},
                status_code=503, headers={"Retry-After": "5"},
            )
        except Exception as error:
            logger.error("request_failed id=%s error=%s", request_id, type(error).__name__)
            response = JSONResponse({"detail": "The request could not be completed."}, status_code=500)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Request-ID"] = request_id
        if response.status_code >= 500:
            logger.warning("request_error id=%s status=%s elapsed_ms=%d",
                           request_id, response.status_code, (perf_counter() - started) * 1000)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return JSONResponse({"detail": "Invalid input. Check the required fields and limits."}, status_code=422)

    return app


app = create_app()
