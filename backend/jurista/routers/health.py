from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz(request: Request) -> dict:
    """Liveness plus which deployment profile this process is serving."""
    s = request.app.state.settings
    return {
        "status": "ok",
        "edition": s.edition,
        "model": s.model_name,
        "model_base_url": s.model_base_url,
    }
