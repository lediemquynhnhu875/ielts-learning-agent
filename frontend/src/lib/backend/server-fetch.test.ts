import { describe, expect, it } from "vitest";
import { createServerFetch } from "./server-fetch";

const ID = "5b0c2a7e-1f4d-4c8a-9d3e-2a6b7c8d9e0f";

function fakeBackend() {
  const calls: { url: string; auth: string | null }[] = [];
  const fetchImpl = (async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), auth: new Headers(init?.headers).get("authorization") });
    return new Response(JSON.stringify({ id: ID }), { status: 200 });
  }) as typeof fetch;
  return { calls, fetchImpl };
}

describe("createServerFetch", () => {
  it("đổi đường dẫn /api/backend/... sang địa chỉ backend thật, kèm token phía server", async () => {
    const backend = fakeBackend();
    const serverFetch = createServerFetch({ backendUrl: "http://127.0.0.1:8000", token: "secret", timeoutMs: 1000, fetchImpl: backend.fetchImpl });
    const res = await serverFetch(`/api/backend/exercises/${ID}/answers`, { method: "GET" });
    expect(res.status).toBe(200);
    expect(backend.calls).toEqual([{ url: `http://127.0.0.1:8000/api/exercises/${ID}/answers`, auth: "Bearer secret" }]);
  });

  it("vẫn chặn đường dẫn ngoài danh sách cho phép", async () => {
    const backend = fakeBackend();
    const serverFetch = createServerFetch({ backendUrl: "http://127.0.0.1:8000", token: "", timeoutMs: 1000, fetchImpl: backend.fetchImpl });
    const res = await serverFetch("/api/backend/health", { method: "GET" });
    expect(res.status).toBe(404);
    expect(backend.calls).toHaveLength(0);
  });
});
