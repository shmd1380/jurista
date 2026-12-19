"""Retrieval endpoint — v0.1 stub.

Hybrid dense+sparse retrieval over pgvector lands with the retrieval ticket;
the response shape below is already final for the frontend contract.
"""

from fastapi import APIRouter, Query, Request

router = APIRouter(prefix="/v1", tags=["retrieval"])


@router.get("/search")
async def search(
    request: Request,
    q: str = Query(min_length=1),
    top_k: int = Query(default=10, ge=1, le=50),
) -> dict:
    s = request.app.state.settings
    return {
        "query": q,
        "top_k": top_k,
        "edition": s.edition,
        "results": [],
        "note": "hybrid dense+sparse retrieval over pgvector lands with the retrieval ticket",
    }
