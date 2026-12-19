"use client";

import { useState } from "react";

type ChatResponse = {
  message?: string;
  citation_gate?: { enabled: boolean; allow_summary_attribution: boolean };
};

export default function Home() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setAnswer("");
    try {
      const res = await fetch("/api/proxy", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          messages: [{ role: "user", content: question }],
        }),
      });
      const body: ChatResponse = await res.json();
      setAnswer(body.message ?? JSON.stringify(body));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ maxWidth: 720, margin: "4rem auto", padding: "0 1rem" }}>
      <h1>Jurista</h1>
      <p>Research assistant for Shiite jurists — v0.1 scaffold (E1 profile).</p>
      <form onSubmit={ask}>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          placeholder="Ask a research question…"
          style={{ width: "100%" }}
        />
        <button type="submit" disabled={busy}>
          {busy ? "Working…" : "Ask"}
        </button>
      </form>
      {answer && (
        <section>
          <h2>Backend response</h2>
          <pre>{answer}</pre>
        </section>
      )}
    </main>
  );
}
