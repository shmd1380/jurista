"""Thin embedding client — pipeline stage 5 entry (rule 1, rule 2).

OpenAI-compatible ``POST {MODEL_BASE_URL}/embeddings`` with ``MODEL_NAME``:
vLLM and Ollama are interchangeable (rule 2: component location is
environment configuration; the contract, not the vendor, is frozen). This
module is deliberately THIN — request shape, response extraction, nothing
else: no caching, no retries, no batching heuristics beyond what the
caller passes.

The ``MODEL_NAME=unset`` default (Settings / compose.yaml) refuses to
embed: silently embedding against a placeholder model name would poison
the index with meaningless vectors; failing fast makes the missing
configuration visible at the call site.
"""

from __future__ import annotations

import httpx

from jurista.config import Settings

__all__ = ["EmbeddingClient", "client_from_settings"]

_UNSET_MODEL = "unset"


class EmbeddingClient:
    """OpenAI-compatible /embeddings client (rule 1: thin, backend-side)."""

    def __init__(
        self, base_url: str, model: str, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        if not base_url:
            raise ValueError("base_url is required (MODEL_BASE_URL)")
        if not model:
            raise ValueError("model is required (MODEL_NAME)")
        if model == _UNSET_MODEL:
            raise ValueError(
                "MODEL_NAME is 'unset' — refusing to embed with a placeholder model "
                "(set MODEL_BASE_URL/MODEL_NAME to a real OpenAI-compatible server)"
            )
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._transport = transport  # dependency injection for tests

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed ``texts`` in one batch; returns vectors in input order."""
        if not texts:
            return []
        with httpx.Client(base_url=self.base_url, transport=self._transport) as client:
            response = client.post("/embeddings", json={"model": self.model, "input": texts})
            response.raise_for_status()
            payload = response.json()
        data = payload.get("data")
        if not isinstance(data, list) or len(data) != len(texts):
            shape = len(data) if isinstance(data, list) else type(data).__name__
            raise ValueError(
                f"embedding server returned {shape} vectors for {len(texts)} inputs"
            )
        ordered = sorted(data, key=lambda item: item.get("index", 0))
        return [item["embedding"] for item in ordered]


def client_from_settings(settings: Settings) -> EmbeddingClient:
    """Wire the client from environment settings (rule 2: env, not code)."""
    return EmbeddingClient(base_url=settings.model_base_url, model=settings.model_name)
