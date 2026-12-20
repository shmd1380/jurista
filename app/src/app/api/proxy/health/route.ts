// Thin proxy — binding rule 1: zero core logic on this path. Everything
// research-related happens in the FastAPI backend. This GET forwarder
// exists so the UI's edition badge (ticket 7) can read /healthz through
// the same server-side env wiring as the chat proxy — pure forwarding,
// no transforms, no business logic.
export const dynamic = "force-dynamic";

export async function GET() {
  const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
  const res = await fetch(`${backend}/healthz`);
  return new Response(res.body, {
    status: res.status,
    headers: { "content-type": "application/json" },
  });
}
