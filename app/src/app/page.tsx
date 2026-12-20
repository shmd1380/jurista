"use client";

import { useEffect, useState } from "react";

// Ticket 7: wire the question form to the REAL backend (tickets 5-6).
// Presentation only (binding rule 1): every research field below is
// rendered VERBATIM from the backend response — rule 3 display fidelity.
// Normalized match keys never appear in any response field, so they can
// never reach this DOM (rule 3 audit: nothing here rewrites text).

type Citation = {
  citation_id: string;
  source_id: string;
  layer: string;
  title: string;
  locator: string;
  snippet: string;
};

type CitationGate = {
  enabled: boolean;
  allow_summary_attribution?: boolean;
  allowed?: boolean;
  mode?: string;
  violations?: string[];
  policy?: string;
};

type ChatResponse = {
  object?: string;
  model?: string;
  stub?: boolean;
  question?: string;
  answer?: string;
  citations?: Citation[];
  citation_gate?: CitationGate;
  message?: string;
  disclaimer?: string;
};

type Health = { status: string; edition: string; model: string };

const EDITION_LABELS: Record<string, string> = {
  "e1-web": "E1 · Web demo (vLLM)",
  "e2-office": "E2 · Office (vLLM)",
  "e3-offline": "E3 · Offline (Ollama)",
};

// Gate transparency (ticket 7): violation codes become plain language —
// a blocked answer explains WHY instead of showing a blank screen.
const VIOLATION_TEXT: Record<string, string> = {
  "unknown-source":
    "A citation named a source that is not registered in the source registry.",
  "invalid-layer":
    "A citation carried a corpus layer that does not exist.",
  "invalid-locator":
    "A citation's locator does not match its layer's citation scheme.",
  "summary-attribution-blocked":
    "A claim pointed at a passage without quoting it, and summary attribution is disabled for this turn.",
  "snippet-not-in-chunk":
    "A quoted passage does not actually occur in the cited source text — the quote could not be verified.",
  "no-citations":
    "The draft carried no verifiable citations, so nothing can be shown.",
  "unresolved-marker":
    "The draft referenced a passage that was not among the retrieved sources.",
};

export default function Home() {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [response, setResponse] = useState<ChatResponse | null>(null);
  const [health, setHealth] = useState<Health | null>(null);

  // Edition badge (ticket 7): which profile serves this session.
  useEffect(() => {
    fetch("/api/proxy/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((body: Health | null) => setHealth(body))
      .catch(() => setHealth(null));
  }, []);

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setResponse(null);
    try {
      const res = await fetch("/api/proxy", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          messages: [{ role: "user", content: question }],
        }),
      });
      const body: ChatResponse = await res.json();
      setResponse(body);
    } catch {
      setResponse({
        citation_gate: { enabled: true, allowed: false, violations: [] },
        message: "The research backend could not be reached.",
      });
    } finally {
      setBusy(false);
    }
  }

  const gate = response?.citation_gate;
  const blocked = gate?.allowed === false;
  const citations = response?.citations ?? [];

  return (
    <main style={{ maxWidth: 760, margin: "3rem auto", padding: "0 1rem" }}>
      <h1>Jurista</h1>
      <p style={{ color: "#555" }}>
        Research assistant for Shiite jurists — research tool, not a mufti; no
        taqlid standard (D-01).
      </p>

      <p style={{ color: "#555" }}>
        Edition profile:{" "}
        <strong>
          {health
            ? (EDITION_LABELS[health.edition] ?? health.edition)
            : "unknown (backend unreachable)"}
        </strong>
        {health?.model ? ` · model: ${health.model}` : ""}
      </p>

      <form onSubmit={ask}>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          dir="auto"
          placeholder="Ask a research question…"
          style={{ width: "100%" }}
        />
        <button type="submit" disabled={busy}>
          {busy ? "Working…" : "Ask"}
        </button>
      </form>

      {response && (
        <section>
          <h2>Response</h2>

          {response.stub && (
            <p style={{ color: "#555" }}>
              {response.message ?? "Backend scaffold: research services not wired yet."}
            </p>
          )}

          {/* Gate transparency (ticket 7): blocked turns explain themselves. */}
          {blocked && (
            <div
              style={{
                border: "1px solid #c0392b",
                background: "#fdf3f2",
                padding: "0.75rem 1rem",
                marginBottom: "1rem",
              }}
            >
              <strong>Blocked by the citation gate.</strong>{" "}
              <span>
                Rule 4 — no chunk, no claim: nothing is shown without a
                verifiable citation.
              </span>
              {gate?.violations && gate.violations.length > 0 && (
                <ul style={{ margin: "0.5rem 0 0" }}>
                  {gate.violations.map((code) => (
                    <li key={code}>{VIOLATION_TEXT[code] ?? `Gate violation: ${code}`}</li>
                  ))}
                </ul>
              )}
              {response.message && <p style={{ margin: "0.5rem 0 0" }}>{response.message}</p>}
              {gate?.policy && (
                <p style={{ margin: "0.5rem 0 0", color: "#777" }}>{gate.policy}</p>
              )}
            </div>
          )}

          {!blocked && response.answer && (
            <>
              <h3>Answer</h3>
              {/* rule 3: verbatim display text, rendered as-is, RTL */}
              <div dir="rtl" style={{ whiteSpace: "pre-wrap" }}>
                {response.answer}
              </div>
            </>
          )}

          {!blocked && citations.length > 0 && (
            <>
              <h3>Citations</h3>
              <ul style={{ listStyle: "none", paddingLeft: 0 }}>
                {citations.map((citation) => (
                  <li
                    key={citation.citation_id}
                    style={{ borderTop: "1px solid #eee", paddingTop: "0.5rem" }}
                  >
                    <div>
                      <strong>[{citation.citation_id}]</strong>{" "}
                      <span dir="rtl">{citation.title}</span> · layer{" "}
                      {citation.layer} ·{" "}
                      <code dir="ltr">{citation.locator}</code>
                    </div>
                    {citation.snippet && (
                      <blockquote
                        dir="rtl"
                        style={{
                          margin: "0.25rem 0 0",
                          borderLeft: "3px solid #ccc",
                          paddingLeft: "0.5rem",
                        }}
                      >
                        {citation.snippet}
                      </blockquote>
                    )}
                    <div style={{ color: "#888", fontSize: "0.85rem" }}>
                      source: {citation.source_id}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          {response.disclaimer && (
            <p style={{ color: "#777", fontSize: "0.9rem" }}>{response.disclaimer}</p>
          )}
        </section>
      )}
    </main>
  );
}
