"""Retrieval endpoint — hybrid dense+sparse over the pgvector index (ticket 5).

The response shape is the frozen frontend contract (stub era, kept
backward-compatible): when no search service is wired on
``app.state.search_service`` the endpoint answers with the empty
contract shape and an honest note. A wired service
(:class:`jurista.search.SearchService`) runs the real hybrid retrieval:
keyboard candidates (ISIRI 9147, query-side only) -> dense (pgvector) +
sparse (BM25) over the normalized match-key space -> reciprocal-rank
fusion; results carry verbatim display text (rule 3).
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

router = APIRouter(prefix="/v1", tags=["retrieval"])

_UNWIRED_NOTE = (
    "retrieval service not wired on this instance — attach "
    "jurista.search.SearchService to app.state.search_service"
)


@router.get("/search")
async def search(
    request: Request,
    q: str = Query(min_length=1),
    top_k: int = Query(default=10, ge=1, le=50),
    layers: Annotated[list[str] | None, Query()] = None,
) -> dict:
    s = request.app.state.settings
    service = getattr(request.app.state, "search_service", None)
    if service is None:
        return {
            "query": q,
            "top_k": top_k,
            "edition": s.edition,
            "results": [],
            "note": _UNWIRED_NOTE,
        }
    try:
        hits = service.search(q, top_k=top_k, layers=layers if layers else [])
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "query": q,
        "top_k": top_k,
        "edition": s.edition,
        "results": [
            {
                "chunk_id": hit.chunk_id,
                "source_id": hit.source_id,
                "layer": hit.layer,
                "locator": hit.locator,
                "text": hit.text,
                "score": hit.score,
            }
            for hit in hits
        ],
        "note": (
            "hybrid dense+sparse over the normalized match-key space; "
            "keyboard candidates merged (ISIRI 9147, query-side only)"
        ),
    }
