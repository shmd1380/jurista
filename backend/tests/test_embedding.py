"""Thin embedding client tests (issue #4 — pipeline stage 5 entry).

The client is a thin OpenAI-compatible /embeddings call wired from
environment settings (rule 2). These tests pin the contract: request
shape, input-order preservation regardless of server data order, empty
batch short-circuit, count-mismatch refusal, placeholder-model refusal,
and no retry magic (server errors propagate).
"""

from __future__ import annotations

import json

import httpx
import pytest

from jurista.config import Settings
from jurista.embedding import EmbeddingClient, client_from_settings


def _handler(prompts_seen: list[dict] | None = None, *, reversed_order: bool = False):
    def handle(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if prompts_seen is not None:
            prompts_seen.append(payload)
        texts = payload["input"]
        data = [
            {"index": i, "embedding": [float(i), 1.0, 2.0]} for i, _text in enumerate(texts)
        ]
        if reversed_order:
            data.reverse()
        return httpx.Response(200, json={"object": "list", "data": data, "model": payload["model"]})

    return handle


def test_request_shape_and_input_order() -> None:
    seen: list[dict] = []
    client = EmbeddingClient(
        "http://model:8000/v1", "test-model", transport=httpx.MockTransport(_handler(seen))
    )
    vectors = client.embed(["نص أول", "نص ثانٍ"])
    assert len(seen) == 1
    assert seen[0] == {"model": "test-model", "input": ["نص أول", "نص ثانٍ"]}
    # input order preserved: text i -> index i
    assert vectors == [[0.0, 1.0, 2.0], [1.0, 1.0, 2.0]]


def test_vectors_reordered_by_index_field() -> None:
    client = EmbeddingClient(
        "http://model:8000/v1",
        "test-model",
        transport=httpx.MockTransport(_handler(reversed_order=True)),
    )
    vectors = client.embed(["أ", "ب"])
    # server returned data reversed; the client must restore input order
    assert vectors == [[0.0, 1.0, 2.0], [1.0, 1.0, 2.0]]


def test_empty_batch_short_circuits() -> None:
    seen: list[dict] = []
    client = EmbeddingClient(
        "http://model:8000/v1", "test-model", transport=httpx.MockTransport(_handler(seen))
    )
    assert client.embed([]) == []
    assert seen == []  # no HTTP call at all


def test_count_mismatch_refused() -> None:
    def handle(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]})

    client = EmbeddingClient(
        "http://model:8000/v1", "m", transport=httpx.MockTransport(handle)
    )
    with pytest.raises(ValueError, match="returned 1 vectors for 2 inputs"):
        client.embed(["one", "two"])


def test_placeholder_model_refused() -> None:
    with pytest.raises(ValueError, match="placeholder model"):
        EmbeddingClient("http://model:8000/v1", "unset")
    with pytest.raises(ValueError, match="model is required"):
        EmbeddingClient("http://model:8000/v1", "")
    with pytest.raises(ValueError, match="base_url is required"):
        EmbeddingClient("", "m")


def test_server_errors_propagate_thin() -> None:
    def handle(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    client = EmbeddingClient(
        "http://model:8000/v1", "m", transport=httpx.MockTransport(handle)
    )
    with pytest.raises(httpx.HTTPStatusError):
        client.embed(["text"])  # thin: no retries, no swallowing


def test_client_from_settings_wiring() -> None:
    settings = Settings(model_base_url="http://vllm:8000/v1/", model_name="embed-v0")
    client = client_from_settings(settings)
    assert client.base_url == "http://vllm:8000/v1"  # trailing slash stripped
    assert client.model == "embed-v0"
