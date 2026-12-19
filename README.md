# Jurista

Research assistant for Shiite jurists: a specialized analytical dictionary, structured problem-solving, and principled presentation of arguments for and against — built over the Imami corpus. Jurista is a **research tool, not a mufti**: it never issues fatwas and applies no taqlid standard of its own. The authoritative design document is [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Editions — parallel, not migrated

One code base, three deployment profiles (decision D-13):

| Edition | Compose profile | Model server | Intended setting |
| --- | --- | --- | --- |
| E1 Web demo | `e1-web` | vLLM | hosted public demo |
| E2 Office | `e2-office` | vLLM | a jurist's office / LAN |
| E3 Offline | `e3-offline` | Ollama | fully offline machines |

## Repository layout

    backend/     FastAPI research backend — ALL core logic (retrieval, generation, citation gating)
    app/         Next.js thin shell — session/auth/proxy only (binding rule 1)
    ingestion/   Structure-aware ingestion pipeline (binding rule 5)
    sources/     Source registry — single source of truth for corpus + citation schemas
    docs/        Architecture, decisions (D-xx), open items (O-xx)

## Binding rules (non-negotiable)

1. The serverless path carries zero core logic.
2. Component location is environment configuration, not code.
3. Display fidelity and retrieval normalization are strictly separated.
4. The citation validator is a hard gate: no chunk, no claim.
5. Structure-aware chunking is a first-class pipeline stage.

## Quickstart

    # E1 web demo (vLLM behind an OpenAI-compatible contract)
    MODEL_NAME=<model-id> docker compose --profile e1-web up --build
    # UI on http://localhost:3000, backend API docs on http://localhost:8000/docs

    # E3 fully offline (Ollama)
    MODEL_BASE_URL=http://ollama:11434/v1 MODEL_NAME=qwen3:8b docker compose --profile e3-offline up --build

`MODEL_BASE_URL` accepts any OpenAI-compatible endpoint (vLLM, Ollama, a remote gateway) — rule 2: which model server serves you is configuration, not code.

## Tests

    cd backend && pip install -e ".[dev]" && pytest -q

## Status

v0.1 scaffold on branch `bootstrap/v0.1-skeleton`; work is tracked in GitHub issues (ingestion → retrieval → generation → UI → eval).
