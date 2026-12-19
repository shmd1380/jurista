"""Chat endpoint — v0.1 stub.

The real pipeline (evidence retrieval -> grounded generation -> citation
gate) lands with the chat-endpoint and citation-gate tickets; the contract
below is already final so the frontend can be built against it.
"""

from typing import Literal

from fastapi import APIRouter, Request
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
