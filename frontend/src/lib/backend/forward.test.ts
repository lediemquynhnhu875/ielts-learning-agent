import { describe, expect, it } from "vitest";
import { forwardToBackend } from "./forward";

const ID = "5b0c2a7e-1f4d-4c8a-9d3e-2a6b7c8d9e0f";
const config = { backendUrl: "http://127.0.0.1:8000", token: "", timeoutMs: 1000 };

type Call = { url: string; init: RequestInit };

/** Backend giả: ghi lại lời gọi và trả phản hồi cho trước. */
function fakeBackend(response: Response | Error) {
  const calls: Call[] = [];
  const fetchImpl = async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), init: init ?? {} });
    if (response instanceof Error) throw response;
    return response;
  };
  return { calls, fetchImpl: fetchImpl as typeof fetch };
}

describe("forwardToBackend", () => {
  it("trả 404 và không gọi backend khi đường dẫn không được phép", async () => {
    const backend = fakeBackend(new Response("{}"));
    const res = await forwardToBackend(new Request("http://x/api/backend/health"), ["health"], {
      ...config,
      fetchImpl: backend.fetchImpl,
    });
    expect(res.status).toBe(404);
    expect(backend.calls).toHaveLength(0);
  });

  it("chuyển tiếp GET tới đúng địa chỉ backend và giữ nguyên mã trạng thái, body", async () => {
    const backend = fakeBackend(new Response(JSON.stringify({ detail: "Exercise not found" }), { status: 404 }));
    const res = await forwardToBackend(new Request(`http://x/api/backend/exercises/${ID}`), ["exercises", ID], {
      ...config,
      fetchImpl: backend.fetchImpl,
    });
    expect(backend.calls[0].url).toBe(`http://127.0.0.1:8000/api/exercises/${ID}`);
    expect(res.status).toBe(404);
    expect(await res.json()).toEqual({ detail: "Exercise not found" });
  });

  it("chuyển tiếp body của POST và gắn token khi có cấu hình", async () => {
    const backend = fakeBackend(new Response(JSON.stringify({ id: ID }), { status: 201 }));
    const body = JSON.stringify({ skill: "reading", topic: "Mangroves" });
    const req = new Request("http://x/api/backend/exercises", { method: "POST", body, headers: { "content-type": "application/json" } });
    const res = await forwardToBackend(req, ["exercises"], { ...config, token: "secret", fetchImpl: backend.fetchImpl });
    const headers = new Headers(backend.calls[0].init.headers);
    expect(res.status).toBe(201);
    expect(backend.calls[0].init.method).toBe("POST");
    expect(backend.calls[0].init.body).toBe(body);
    expect(headers.get("authorization")).toBe("Bearer secret");
  });

  it("không gửi header authorization khi không cấu hình token", async () => {
    const backend = fakeBackend(new Response("{}"));
    await forwardToBackend(new Request(`http://x/api/backend/traces/${ID}`), ["traces", ID], {
      ...config,
      fetchImpl: backend.fetchImpl,
    });
    expect(new Headers(backend.calls[0].init.headers).has("authorization")).toBe(false);
  });

  it("trả 502 khi không kết nối được backend", async () => {
    const backend = fakeBackend(new TypeError("fetch failed"));
    const res = await forwardToBackend(new Request(`http://x/api/backend/traces/${ID}`), ["traces", ID], {
      ...config,
      fetchImpl: backend.fetchImpl,
    });
    expect(res.status).toBe(502);
  });

  it("trả 504 khi backend phản hồi quá thời gian chờ", async () => {
    const backend = fakeBackend(new DOMException("timed out", "TimeoutError"));
    const res = await forwardToBackend(new Request(`http://x/api/backend/traces/${ID}`), ["traces", ID], {
      ...config,
      fetchImpl: backend.fetchImpl,
    });
    expect(res.status).toBe(504);
  });
});
