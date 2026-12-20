"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from jurista.config import Settings
from jurista.routers import chat, health, retrieval


def create_app(
    settings: Settings | None = None,
    *,
    search_service=None,
) -> FastAPI:
    """Build the app; ``search_service`` (ticket 5) wires real retrieval.

    Deployments construct :class:`jurista.search.SearchService` from the
    environment (rule 2) and pass it in; unwired instances keep serving
    the frozen stub contract on /v1/search.
    """
    settings = settings or Settings()
    app = FastAPI(
        title="Jurista Research Backend",
        version="0.1.0",
        description=(
            "All core logic lives here. The Next.js app is a thin shell "
            "(binding rule 1); which model server and database serve this "
            "process is environment configuration (binding rule 2)."
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = settings
    app.state.search_service = search_service
    app.include_router(health.router)
    app.include_router(retrieval.router)
    app.include_router(chat.router)
    return app


app = create_app()
