"""Staff and demo endpoints. Mounted only in demo mode: traces hold internal information."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from card_agent.container import Container

router = APIRouter(prefix="/api", tags=["staff"])


def _container(request: Request) -> Container:
    return request.app.state.container


@router.get("/customers")
def customers(request: Request) -> list[dict]:
    return _container(request).bank.customer_directory()


@router.get("/traces")
def traces(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    return _container(request).traces.recent(min(max(limit, 1), 200))


@router.get("/traces/{trace_id}")
def trace(request: Request, trace_id: str) -> dict[str, Any]:
    found = _container(request).traces.get(trace_id)
    if found is None:
        raise HTTPException(404, "Unknown trace.")
    return found


@router.get("/metrics")
def metrics(request: Request) -> dict[str, Any]:
    return _container(request).traces.metrics()


@router.get("/evaluations")
def evaluations(request: Request) -> dict[str, Any]:
    path = _container(request).settings.evals_dir / "results" / "latest.json"
    if not path.exists():
        raise HTTPException(404, "No evaluation has been run yet.")
    return json.loads(path.read_text(encoding="utf-8"))
