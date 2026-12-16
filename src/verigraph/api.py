"""Read-only FastAPI surface: violations, proposals, review queue, explorer.

Step 6.20 adds the graph-explorer/query endpoints. All connections are
opened read-only (SQLite ``mode=ro``); there is deliberately no raw-SQL
or write endpoint, and every assertion returned carries its status and
source so contested/unknown values cannot be consumed as settled fact.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from verigraph import explorer

# Interactive docs are disabled: this is a read-only JSON surface and the
# OpenAPI schema (kept) is the machine-readable contract. Step 6.22.
app = FastAPI(
    title="VeriGraph API", version="0.2.0", docs_url=None, redoc_url=None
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
    # Never leak internals (paths, SQL, env values) in a 500 body.
    return JSONResponse(status_code=500, content={"detail": "Internal error"})


def _database() -> sqlite3.Connection:
    path = Path(os.environ.get("VERIGRAPH_DATABASE", "data/graph/verigraph.sqlite"))
    try:
        return explorer.connect_readonly(path)
    except FileNotFoundError:
        raise HTTPException(
            status_code=503, detail="Graph database is not available"
        ) from None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/violations")
def violations(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    connection = _database()
    rows = connection.execute(
        "SELECT * FROM violations ORDER BY rank LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/repairs")
def repairs(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    connection = _database()
    rows = connection.execute(
        "SELECT case_id, action, route, confidence, status FROM repair_proposals LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/reviews")
def reviews(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    connection = _database()
    rows = connection.execute(
        "SELECT * FROM review_queue ORDER BY case_id LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/summary")
def summary() -> dict:
    return explorer.graph_summary(_database())


@app.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=200),
    entity_type: str | None = Query(None, max_length=64),
    limit: int = Query(25, ge=1, le=explorer.MAX_LIMIT),
) -> list[dict]:
    return explorer.search_entities(
        _database(), q, entity_type=entity_type, limit=limit
    )


@app.get("/entity")
def entity(
    entity_id: str = Query(..., min_length=1, max_length=500),
    limit: int = Query(200, ge=1, le=explorer.MAX_LIMIT),
) -> dict:
    detail = explorer.entity_detail(_database(), entity_id, limit=limit)
    if detail is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return detail


@app.get("/neighbourhood")
def neighbourhood(
    entity_id: str = Query(..., min_length=1, max_length=500),
    depth: int = Query(1, ge=1, le=2),
    max_nodes: int = Query(60, ge=1, le=explorer.MAX_NODES),
) -> dict:
    result = explorer.neighbourhood(
        _database(), entity_id, depth=depth, max_nodes=max_nodes,
        exclude_predicates=("cites",),
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    return result


@app.get("/contested")
def contested(limit: int = Query(25, ge=1, le=explorer.MAX_LIMIT)) -> list[dict]:
    return explorer.contested_queue(_database(), limit=limit)


@app.get("/dashboard")
def dashboard() -> dict:
    reports = Path(os.environ.get("VERIGRAPH_REPORTS", "reports"))
    data = Path(os.environ.get("VERIGRAPH_DATA", "data"))
    return explorer.evaluation_dashboard(reports, data)
