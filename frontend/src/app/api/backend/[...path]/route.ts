import { forwardToBackend } from "@/lib/backend/forward";
import { backendConfig } from "@/lib/backend/server-fetch";

/**
 * Route trung gian tới backend UC-04 (backend không bật CORS).
 * BACKEND_URL và API_TOKEN chỉ đọc phía server, không có tiền tố NEXT_PUBLIC_ (xem backendConfig).
 * Sinh bài có thể mất vài chục giây đến vài phút (tối đa 3 lần sinh): chờ tối đa 300 giây (5 phút).
 */
export const maxDuration = 300;

export async function GET(request: Request, ctx: RouteContext<"/api/backend/[...path]">) {
  const { path } = await ctx.params;
  return forwardToBackend(request, path, backendConfig());
}

export async function POST(request: Request, ctx: RouteContext<"/api/backend/[...path]">) {
  const { path } = await ctx.params;
  return forwardToBackend(request, path, backendConfig());
}
