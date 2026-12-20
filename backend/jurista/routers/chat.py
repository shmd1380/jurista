"""Chat endpoint — grounded generation + citation-gate wiring (ticket 6).

Unwired instances keep the frozen stub contract exactly (the stub tests
pin citation_gate.enabled and the per-turn allow_summary_attribution
mirror). A wired :class:`jurista.generation.GenerationService` runs the
real pipeline: retrieval over registered indexed chunks → prompt → model
draft with [S#] markers → the REAL rule-4 gate → response. A blocked turn
ships no answer body, only violations — refusal is a feature.
"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/v1", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    # Summary attribution may be enabled for a single turn on request only;
    # it is never a global default.
    allow_summary_attribution: bool = False


@router.post("/chat")
async def chat(req: ChatRequest, request: Request) -> dict:
    s = request.app.state.settings
    service = getattr(request.app.state, "chat_service", None)
    if service is None:
        return {
            "object": "jurista.chat.response",
            "model": s.model_name,
            "stub": True,
            "citation_gate": {
                "enabled": True,
                "allow_summary_attribution": req.allow_summary_attribution,
                "policy": "no chunk, no claim — enforcement lands with the citation-gate ticket",
            },
            "message": "v0.1 scaffold: grounded generation and gate wiring are tracked as v0.1 tickets.",
        }
    try:
        return service.chat(
            [message.model_dump() for message in req.messages],
            allow_summary_attribution=req.allow_summary_attribution,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
