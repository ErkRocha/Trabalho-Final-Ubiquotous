from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .db import init_db
from .routers import users


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(users.router)

@app.exception_handler(RequestValidationError)
async def validacao(request: Request, exc: RequestValidationError):
    erros = exc.errors()
    campo = ".".join(str(p) for p in erros[0]["loc"] if p != "body") if erros else ""
    msg = f"dados inválidos ({campo})" if campo else "dados inválidos"
    return JSONResponse(status_code=400, content={"error": msg})


@app.exception_handler(HTTPException)
async def erro_http(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
