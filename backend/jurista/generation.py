"""Grounded generation — /v1/chat pipeline (ticket 6, §7.2 rule 4).

Pipeline: retrieval (SearchService) → prompt assembly → model draft →
[S#] marker parsing → citation building → the REAL rule-4 gate
(``jurista.citations.gate_answer``) → response payload.

Prompt discipline (rule 1/5): the model sees ONLY the retrieved chunks of
registered, indexed sources — never free-web content. The system prompt
fixes the marker protocol: [S#] markers map 1:1 to the provided passages,
and every used marker must be echoed in a ``Sources:`` tail with a
VERBATIM guillemet-quoted passage («...»). The gate verifies each quote
against the stored chunk text through matching-only normalization — a
fabricated quote blocks the answer. Refusal is a feature: a blocked turn
ships NO answer body, only the violation codes and why.

Service-level violation code (beyond the gate's frozen set):
``unresolved-marker`` — the draft used an [S#] marker with no matching
passage (the model invented a citation); such a turn is blocked, never
shipped with an unbacked marker.

With zero retrieved passages the model is not called at all: there is
nothing to ground on, so the turn refuses with ``no-citations``.

No-fatwa framing (D-01): every response carries the research-assistant
disclaimer; L6 risalahs are research evidence only (D-03). Model identity
is environment configuration (rule 2): MODEL_BASE_URL / MODEL_NAME swap
without code changes.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import httpx

from jurista.citations import Citation, gate_answer, parse_citation_markers
from jurista.config import Settings
from jurista.search import SearchResult, citation_locator

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["ChatClient", "GenerationService", "build_messages", "chat_client_from_settings"]

_UNSET_MODEL = "unset"
# tail line: [S1] «verbatim quote» — group 1 = "S1", group 2 = the quote
_SOURCES_TAIL_RE = re.compile(r"^\[(S\d+)\]\s*«([^»]*)»\s*$")
_DISCLAIMER = (
    "Research assistant — not a mufti and no taqlid standard (D-01); "
    "modern risalahs are research evidence only (D-03)."
)


class ChatClient:
    """Thin OpenAI-compatible /chat/completions client (rule 1: backend-side)."""

    def __init__(
        self, base_url: str, model: str, *, transport: httpx.BaseTransport | None = None
    ) -> None:
        if not base_url:
            raise ValueError("base_url is required (MODEL_BASE_URL)")
        if not model:
            raise ValueError("model is required (MODEL_NAME)")
        if model == _UNSET_MODEL:
            raise ValueError(
                "MODEL_NAME is 'unset' — refusing to generate with a placeholder model "
                "(set MODEL_BASE_URL/MODEL_NAME to a real OpenAI-compatible server)"
            )
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._transport = transport  # dependency injection for tests

    def complete(self, messages: list[dict]) -> str:
        """One chat turn; returns the assistant message content."""
        with httpx.Client(base_url=self.base_url, transport=self._transport) as client:
            response = client.post(
                "/chat/completions", json={"model": self.model, "messages": messages}
            )
            response.raise_for_status()
            payload = response.json()
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise TypeError("chat server returned no choices")
        content = choices[0].get("message", {}).get("content")
        if not isinstance(content, str):
            raise TypeError("chat server returned no message content")
        return content


def chat_client_from_settings(settings: Settings) -> ChatClient:
    """Wire the chat client from environment settings (rule 2: env, not code)."""
    return ChatClient(base_url=settings.model_base_url, model=settings.model_name)


def build_messages(question: str, passages: list[SearchResult]) -> list[dict]:
    """System + user prompt over the retrieved passages ONLY (rule 1/5)."""
    context_parts = []
    for index, hit in enumerate(passages, start=1):
        locator = citation_locator(hit.work_slug, hit.layer, hit.locator)
        context_parts.append(f"[S{index}] ({hit.source_id} | {hit.layer} | {locator})\n{hit.text}")
    system = (
        "You are Jurista, a research assistant for juristic inquiry. You are NOT "
        "a mufti and you apply no taqlid standard (D-01); modern risalah passages "
        "are research evidence only (D-03).\n"
        "Answer ONLY from the numbered passages provided. Attach an [S#] marker "
        "(e.g. [S1]) after every claim, mapping to the passage that supports it. "
        "Never cite a passage that was not provided; never invent sources or "
        "citations. If the passages do not answer the question, say exactly that.\n"
        "End your reply with a 'Sources:' tail: one line per used marker, each "
        "quoting VERBATIM (inside guillemets) the supporting text from that "
        "passage, e.g. Sources: [S1] <exact quote from passage S1>"
    )
    user = f"{question}\n\n--- Passages ---\n" + "\n\n".join(context_parts)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _split_sources_tail(draft: str) -> tuple[str, dict[str, str]]:
    """Split a draft into (answer body, {marker: verbatim quote}).

    The tail starts at a bare ``Sources:`` line; each tail line is
    ``[S1] <quote>`` keyed by its LITERAL marker (with brackets, matching
    :func:`jurista.citations.parse_citation_markers`) — a tail that skips
    or reorders markers maps each quote to the marker it names.
    """
    lines = (draft or "").splitlines()
    tail_start = None
    for index, line in enumerate(lines):
        if line.strip().lower() == "sources:":
            tail_start = index
            break
    if tail_start is None:
        return (draft or "").strip(), {}
    quotes: dict[str, str] = {}
    for line in lines[tail_start + 1 :]:
        match = _SOURCES_TAIL_RE.match(line.strip())
        if match:
            quotes[f"[{match.group(1)}]"] = match.group(2).strip()
    return "\n".join(lines[:tail_start]).strip(), quotes


class GenerationService:
    """Retrieval → grounded draft → rule-4 gate (ticket 6)."""

    def __init__(
        self,
        search_service,
        chat_client,  # ChatClient-compatible: complete(messages) -> str
        settings: Settings,
        registry_path: str | Path = "sources/registry.yaml",
    ) -> None:
        from jurista.evals.registry import load_registry

        self._search = search_service
        self._client = chat_client
        self._settings = settings
        registry = load_registry(registry_path)
        self._registered = registry.source_ids
        # Ticket 7: citations carry the work's DISPLAY title (registry, rule 3 —
        # verbatim; never normalized). Arabic first (the corpus language), then
        # the other registered display strings, then the bare source id.
        self._titles: dict[str, str] = {}
        for source in registry.sources:
            display = source.source_id
            for key in ("ar", "fa", "en"):
                value = source.title.get(key)
                if isinstance(value, str) and value.strip():
                    display = value.strip()
                    break
            self._titles[source.source_id] = display

    def chat(
        self,
        messages: list[dict],
        *,
        allow_summary_attribution: bool = False,
        top_k: int = 5,
    ) -> dict:
        """One grounded turn; never raises for gate outcomes (refusal is a feature)."""
        question = next(
            (m.get("content", "") for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        if not question.strip():
            raise ValueError("no user message in the turn")

        passages = self._search.search(question, top_k=top_k)
        if not passages:
            return self._refusal(
                question,
                allow_summary_attribution,
                violations=["no-citations"],
                detail="no indexed passages matched the question",
            )

        draft = self._client.complete(build_messages(question, passages))
        body, quotes = _split_sources_tail(draft)

        citations: list[Citation] = []
        unresolved = False
        for marker in parse_citation_markers(body):
            index = int(marker[2:-1]) - 1
            if not 0 <= index < len(passages):
                unresolved = True  # model invented a marker — block, never ship
                continue
            hit = passages[index]
            citations.append(
                Citation(
                    citation_id=marker[1:-1],
                    source_id=hit.source_id,
                    layer=hit.layer,
                    locator=citation_locator(hit.work_slug, hit.layer, hit.locator),
                    snippet=quotes.get(marker, ""),
                )
            )

        report = gate_answer(
            citations,
            registered_source_ids=self._registered,
            chunk_text_lookup=self._search.lookup,
            allow_summary_attribution=allow_summary_attribution,
        )
        violations = list(report.violations)
        if unresolved and "unresolved-marker" not in violations:
            violations.append("unresolved-marker")
        allowed = report.allowed and not unresolved

        return {
            "object": "jurista.chat.response",
            "model": self._settings.model_name,
            "stub": False,
            "question": question,
            "answer": body if allowed else "",
            "citations": [
                {
                    "citation_id": c.citation_id,
                    "source_id": c.source_id,
                    "layer": c.layer,
                    "title": self._titles.get(c.source_id, ""),
                    "locator": c.locator,
                    "snippet": c.snippet,
                }
                for c in citations
            ],
            "citation_gate": {
                "enabled": True,
                "allow_summary_attribution": allow_summary_attribution,
                "allowed": allowed,
                "mode": report.mode,
                "violations": violations,
                "policy": "no chunk, no claim (rule 4); refusal is a feature",
            },
            "disclaimer": _DISCLAIMER,
        }

    def _refusal(
        self,
        question: str,
        allow_summary_attribution: bool,
        *,
        violations: list[str],
        detail: str,
    ) -> dict:
        return {
            "object": "jurista.chat.response",
            "model": self._settings.model_name,
            "stub": False,
            "question": question,
            "answer": "",
            "citations": [],
            "citation_gate": {
                "enabled": True,
                "allow_summary_attribution": allow_summary_attribution,
                "allowed": False,
                "mode": "summary",
                "violations": violations,
                "policy": "no chunk, no claim (rule 4); refusal is a feature",
            },
            "message": detail,
            "disclaimer": _DISCLAIMER,
        }
