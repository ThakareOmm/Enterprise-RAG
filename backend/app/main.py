from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .api import admin, auth, chat, documents, drive
from .config import Settings
from .db import initialize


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
                initialize(conn, app.state.settings)
            app.state.pool = pool
            app.state.http = client
            yield

    app = FastAPI(title="Enterprise Knowledge Assistant", lifespan=lifespan)
    for router in (auth.router, documents.router, chat.router, admin.router, drive.router):
        app.include_router(router, prefix="/api")

    @app.get("/api/health")
    def health():
        return {"status": "online"}

    @app.middleware("http")
    async def protect_api_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return JSONResponse({"detail": "Invalid input. Check the required fields and limits."}, status_code=422)

    return app


app = create_app()
