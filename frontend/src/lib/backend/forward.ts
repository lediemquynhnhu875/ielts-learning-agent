import { resolveBackendPath } from "./proxy-rules";

export type ForwardConfig = {
  /** Địa chỉ backend, chỉ đọc phía server (BACKEND_URL). */
  backendUrl: string;
  /** API_TOKEN của backend; rỗng là không gửi header. Không bao giờ lộ ra trình duyệt. */
  token: string;
  timeoutMs: number;
  fetchImpl?: typeof fetch;
};

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

/**
 * Chuyển tiếp request từ trình duyệt tới backend UC-04.
 * Backend không bật CORS nên trình duyệt gọi qua route này; chỉ endpoint trong proxy-rules được đi qua.
 */
export async function forwardToBackend(request: Request, segments: string[], config: ForwardConfig): Promise<Response> {
  const path = resolveBackendPath(request.method, segments);
  if (!path) return json(404, { detail: "Not found" });

  const headers = new Headers({ accept: "application/json" });
  if (request.method === "POST") headers.set("content-type", "application/json");
  if (config.token) headers.set("authorization", `Bearer ${config.token}`);

  const fetchImpl = config.fetchImpl ?? fetch;
  try {
    const upstream = await fetchImpl(`${config.backendUrl.replace(/\/+$/, "")}${path}`, {
      method: request.method,
      headers,
      body: request.method === "POST" ? await request.text() : undefined,
      signal: AbortSignal.timeout(config.timeoutMs),
      cache: "no-store",
    });
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: { "content-type": upstream.headers.get("content-type") ?? "application/json" },
    });
  } catch (error) {
    const timedOut = error instanceof DOMException && (error.name === "TimeoutError" || error.name === "AbortError");
    return timedOut
      ? json(504, { error: "backend_timeout", message: "Backend phản hồi quá lâu. Thử lại sau." })
      : json(502, { error: "backend_unreachable", message: "Không kết nối được backend." });
  }
}
