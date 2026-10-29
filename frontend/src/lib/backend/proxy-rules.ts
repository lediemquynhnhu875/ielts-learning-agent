/**
 * Danh sách endpoint backend mà route trung gian `/api/backend/...` được phép chuyển tiếp.
 * Chỉ các endpoint UC-04 (docs/uc04.md); mọi đường dẫn khác bị từ chối.
 * `id` và `trace_id` phải là UUID (backend cũng khai báo kiểu UUID), chặn chèn đường dẫn.
 */

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const isUuid = (value: string) => UUID.test(value);

/** Trả về đường dẫn backend tương ứng, hoặc `null` nếu không được phép. */
export function resolveBackendPath(method: string, segments: string[]): string | null {
  const [resource, id, sub, ...rest] = segments;
  if (rest.length > 0) return null;

  if (method === "POST") {
    return resource === "exercises" && id === undefined ? "/api/exercises" : null;
  }
  if (method !== "GET" || id === undefined || !UUID.test(id)) return null;

  if (resource === "exercises" && sub === undefined) return `/api/exercises/${id}`;
  if (resource === "exercises" && sub === "answers") return `/api/exercises/${id}/answers`;
  if (resource === "traces" && sub === undefined) return `/api/traces/${id}`;
  return null;
}
