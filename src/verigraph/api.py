"""Read-only FastAPI surface over SQLite or PostgreSQL (Step 6.31).

Backend selection is explicit: ``VERIGRAPH_BACKEND=sqlite`` (default,
``VERIGRAPH_DATABASE`` path) or ``VERIGRAPH_BACKEND=postgres``
(``VERIGRAPH_DATABASE_URL`` DSN, read-only transaction).  There is no raw
SQL or write endpoint, and every assertion returned carries status/source.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from verigraph import explorer
from verigraph.backend import backend_from_env

app = FastAPI(
    title="VeriGraph API", version="0.3.0", docs_url=None, redoc_url=None
)

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in _SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "Internal error"})


def _backend():
    try:
        return backend_from_env()
    except (FileNotFoundError, RuntimeError):
        raise HTTPException(
            status_code=503, detail="Graph database is not available"
        ) from None


def _call(method: str, *args, **kwargs):
    try:
        return getattr(_backend(), method)(*args, **kwargs)
    except FileNotFoundError:
        raise HTTPException(
            status_code=503, detail="Graph database is not available"
        ) from None


@app.get("/health")
def health() -> dict[str, str]:
    backend = os.environ.get("VERIGRAPH_BACKEND", "sqlite").strip().casefold()
    return {"status": "ok", "backend": backend}


@app.get("/violations")
def violations(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    return _call("violations", limit)


@app.get("/repairs")
def repairs(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    return _call("repairs", limit)


@app.get("/reviews")
def reviews(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    return _call("reviews", limit)


@app.get("/summary")
def summary() -> dict:
    return _call("summary")


@app.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=200),
    entity_type: str | None = Query(None, max_length=64),
    limit: int = Query(25, ge=1, le=explorer.MAX_LIMIT),
) -> list[dict]:
    return _call("search", q, entity_type=entity_type, limit=limit)


@app.get("/entity")
def entity(
    entity_id: str = Query(..., min_length=1, max_length=500),
    limit: int = Query(200, ge=1, le=explorer.MAX_LIMIT),
) -> dict:
    detail = _call("entity", entity_id, limit=limit)
    if detail is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return detail


@app.get("/neighbourhood")
def neighbourhood(
    entity_id: str = Query(..., min_length=1, max_length=500),
    depth: int = Query(1, ge=1, le=2),
    max_nodes: int = Query(60, ge=1, le=explorer.MAX_NODES),
) -> dict:
    result = _call(
        "neighbourhood", entity_id, depth=depth, max_nodes=max_nodes
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return result


@app.get("/contested")
def contested(limit: int = Query(25, ge=1, le=explorer.MAX_LIMIT)) -> list[dict]:
    return _call("contested", limit)


@app.get("/similar")
def similar(
    entity_id: str = Query(..., min_length=1, max_length=500),
    limit: int = Query(10, ge=1, le=explorer.MAX_LIMIT),
) -> list[dict]:
    result = _call("similar", entity_id, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return result


@app.get("/dashboard")
def dashboard() -> dict:
    reports = Path(os.environ.get("VERIGRAPH_REPORTS", "reports"))
    data = Path(os.environ.get("VERIGRAPH_DATA", "data"))
    return explorer.evaluation_dashboard(reports, data)
