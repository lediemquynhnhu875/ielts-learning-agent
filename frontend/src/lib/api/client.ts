import { toApiError } from "./errors";

/** Mọi lời gọi đi qua route trung gian của Next.js (backend không bật CORS). */
export const BASE = "/api/backend";

/** Gọi route trung gian; lỗi HTTP và lỗi mạng đổi thành ApiError. Dùng chung cho mọi client API. */
export async function request<T>(path: string, init: RequestInit, fetchImpl: typeof fetch): Promise<T> {
  let response: Response;
  try {
    response = await fetchImpl(`${BASE}${path}`, { ...init, cache: "no-store" });
  } catch {
    throw toApiError(0, null);
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw toApiError(response.status, body);
  return body as T;
}
