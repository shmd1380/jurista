// Thin proxy — binding rule 1: zero core logic on this path. Everything
// research-related happens in the FastAPI backend.
export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
  const body = await req.text();
  const res = await fetch(`${backend}/v1/chat`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body,
  });
  return new Response(res.body, {
    status: res.status,
    headers: { "content-type": "application/json" },
  });
}
