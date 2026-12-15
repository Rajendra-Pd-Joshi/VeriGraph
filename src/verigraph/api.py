"""Read-only FastAPI surface for violations, proposals and review queue."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException

app = FastAPI(title="VeriGraph API", version="0.1.0")


def _database() -> sqlite3.Connection:
    path = Path(os.environ.get("VERIGRAPH_DATABASE", "data/graph/verigraph.sqlite"))
    if not path.exists():
        raise HTTPException(status_code=503, detail="Graph database is not available")
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/violations")
def violations(limit: int = 50) -> list[dict]:
    connection = _database()
    rows = connection.execute(
        "SELECT * FROM violations ORDER BY rank LIMIT ?", (min(limit, 500),)
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/repairs")
def repairs(limit: int = 50) -> list[dict]:
    connection = _database()
    rows = connection.execute(
        "SELECT case_id, action, route, confidence, status FROM repair_proposals LIMIT ?",
        (min(limit, 500),),
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/reviews")
def reviews(limit: int = 50) -> list[dict]:
    connection = _database()
    rows = connection.execute(
        "SELECT * FROM review_queue ORDER BY case_id LIMIT ?", (min(limit, 500),)
    ).fetchall()
    return [dict(row) for row in rows]
