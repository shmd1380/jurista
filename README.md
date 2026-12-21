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
    docs/        Architecture, decisions (D-xx), open items (O-xx), owner runbook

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

## Building the index

    # from the repo root, after the compose db is up (pgvector/pgvector:pg16)
    python -m jurista.indexer

Idempotent re-index over the registered sources only (rule 5); rerun after changing `MODEL_NAME` — embeddings live in the normalized match-key space on both index and query sides, and the vector column has no fixed dimension, so a model swap never needs DDL.

## Tests

    cd backend && pip install -e ".[dev]" && pytest -q

CI runs the same gates on every push/PR: ruff ×2, backend + ingestion tests (the pgvector integration tests run against a disposable real server), the golden eval (rule 4 gate pass-rate 1.0), and the `next build`.

## Status

v0.1 vertical slice complete: tickets #1–#7 landed — registry + §4.3 loader, parser → StructureNode, normalize → embed → pgvector, hybrid dense+sparse retrieval with ISIRI 9147 keyboard candidates, grounded generation with the rule-4 citation gate wired, and the UI rendering answers, citations and gate explanations end to end; the golden eval stays green in CI. Open item O-2 (license review of sistani.org) still gates any ingestion batch beyond the quotation-scale fixture.

The corpus has a second vertical slice (ticket #23, decision D-19): the classical-fiqh layer L8 opens with al-Rawdha al-Bahiyya (Sharh al-Lum'a) — the Kitab al-Tahara wudu section registered as a quotation-scale fixture with a matn/sharh-aware parser; O-2 and the owner's print verification still gate anything beyond it.

A cross-check edition of the same wudu section — the Majma' al-Fikr al-Islami rendering (الطبعة الحديثة, 1424ق = 1382, via ghbook.ir; ticket #25) — is registered with its own edition pin and fixture, and the cross-edition agreement evidence (normalized token-sequence similarity, pinned in tests) backs the first fixture's fidelity. O-2 reviews for eshia and ghbook, and the owner's print verifications, still gate anything beyond quotation scale.

L5 gains its first named work: Fara'id al-Usul (al-Ansari), the Majma'
committee edition via ghbook.ir (ticket #26) — a quotation-scale opening
fixture (التمهید + المقصد الأوّل فی القطع, ghbook reader pages 25-30)
parsed through the sharh parser's page-flow path.

The human operations runbook for the classical-fiqh pilot — steps that
require the owner, the ghbook text-source ruling, and compliance boundaries —
lives in [`docs/OPERATIONS-RAWDA-TAHARA.md`](docs/OPERATIONS-RAWDA-TAHARA.md)
(v1.1: English conversion of the bilingual working manual, merged with the
v1.0 evidence base).
