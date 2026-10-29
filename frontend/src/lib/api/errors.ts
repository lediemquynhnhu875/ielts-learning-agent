/**
 * Chuyển phản hồi lỗi của backend UC-04 thành thông báo hiển thị được.
 * Hình dạng lỗi theo backend/ielts_agent/api/main.py:
 * - lỗi sinh bài: `{ error, message, trace_id }` (400, 422, 503)
 * - CSDL chưa sẵn sàng: 503 `{ error: "database_unavailable", message }`
 * - không tìm thấy / token sai: `{ detail: string }` (404, 401)
 * - request sai kiểu: 422 `{ detail: [...] }`
 */

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string | null = null,
    readonly traceId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ErrorBody = { error?: unknown; message?: unknown; trace_id?: unknown; detail?: unknown };

const asString = (value: unknown) => (typeof value === "string" && value.trim() ? value : null);

export function toApiError(status: number, body: unknown): ApiError {
  const data: ErrorBody = body && typeof body === "object" ? (body as ErrorBody) : {};
  const code = asString(data.error);
  const message = asString(data.message);
  const traceId = asString(data.trace_id);

  if (status === 0) return new ApiError("Không kết nối được backend.", 0);
  // Lỗi provider có thể chứa nội dung thô của dịch vụ LLM: không hiển thị nguyên văn.
  if (code === "provider_error") {
    return new ApiError("Dịch vụ sinh bài đang lỗi hoặc chưa được cấu hình. Thử lại sau.", status, code, traceId);
  }
  if (code && message) return new ApiError(message, status, code, traceId);
  if (status === 404) return new ApiError("Không tìm thấy bài.", status);
  if (status === 401) return new ApiError("Backend yêu cầu token hợp lệ (API_TOKEN).", status);
  if (status === 422) return new ApiError("Yêu cầu không hợp lệ.", status);
  if (status === 504) return new ApiError("Backend phản hồi quá lâu. Thử lại sau.", status);
  return new ApiError(`Lỗi không xác định (HTTP ${status}).`, status);
}
