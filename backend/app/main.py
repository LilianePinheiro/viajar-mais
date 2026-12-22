import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import auth
from .api.routes import public, router
from .config import get_settings
from .logging_setup import setup

setup()
log = logging.getLogger("viajar.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    auth.check_startup()
    yield


_dev = get_settings().is_dev
app = FastAPI(title="Viajar mais em Família", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs" if _dev else None, redoc_url=None, openapi_url="/api/openapi.json" if _dev else None)
app.include_router(public)
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, e: RequestValidationError):
    err = e.errors()[0]
    msg = str(err["msg"]).removeprefix("Value error, ")
    where = ".".join(str(x) for x in err["loc"] if x not in ("body", "query"))
    return JSONResponse({"detail": msg if err["type"] == "value_error" else f"Campo inválido ({where}): {msg}"}, 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, e: Exception):
    log.exception("erro em %s", request.url.path, exc_info=e)
    return JSONResponse({"detail": "Erro interno. O detalhe está no log do servidor."}, 500)
