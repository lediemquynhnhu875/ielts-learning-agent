const allowed = new Set([
  "dashboard",
  "me",
  "health",
  "auth/signup",
  "auth/login",
  "auth/logout",
  "uc05/start",
  "uc05/decide",
  "memory/edit",
  "memory/delete",
  "memory/observe",
  "memory/clean",
  "goal/update",
  "uc06/start",
  "uc06/answer",
  "restart",
  "uc05/pending",
  "attempts/suggest",
  "cards/generate",
  "cards/add",
  "eval/storage-retry",
  "sentence/grade",
]);

async function forward(request: Request, ctx: RouteContext<"/api/study/[...path]">) {
  const { path } = await ctx.params;
  const endpoint = path.join("/");
  const getOnly = ["dashboard", "me", "health"].includes(endpoint);
  if (!allowed.has(endpoint) || (getOnly ? request.method !== "GET" : request.method !== "POST")) {
    return Response.json({ error: "Not found" }, { status: 404 });
  }

  const base = process.env.STUDY_BACKEND_URL || "http://127.0.0.1:8766";
  try {
    const search = request.method === "GET" ? new URL(request.url).search : "";
    const upstream = await fetch(`${base.replace(/\/+$/, "")}/api/${endpoint}${search}`, {
      method: request.method,
      headers: {
        ...(request.method === "POST" ? { "content-type": "application/json" } : {}),
        ...(request.headers.get("cookie") ? { cookie: request.headers.get("cookie")! } : {}),
        ...(request.headers.get("x-forwarded-proto") ? { "x-forwarded-proto": request.headers.get("x-forwarded-proto")! } : {}),
      },
      body: request.method === "POST" ? await request.text() : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(300_000),
    });
    const headers = new Headers({ "content-type": upstream.headers.get("content-type") ?? "application/json" });
    for (const cookie of upstream.headers.getSetCookie()) headers.append("set-cookie", cookie);
    return new Response(upstream.body, { status: upstream.status, headers });
  } catch (error) {
    const detail = error instanceof Error ? error.message : "unknown connection error";
    return Response.json(
      { error: "study_backend_unreachable", message: `Study API không phản hồi tại ${base}. Hãy chạy python -m app.study_api --port 8766 và kiểm tra /api/study/health. (${detail})` },
      { status: 502 },
    );
  }
}

export const maxDuration = 300;
export const GET = forward;
export const POST = forward;
