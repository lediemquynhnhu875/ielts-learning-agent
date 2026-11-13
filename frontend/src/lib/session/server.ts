import { cookies } from "next/headers";
import type { SessionUser } from "@/mock-data/session";
import { parseRole, ROLE_COOKIE, sessionFor } from "./role";

/** Người dùng của request hiện tại (đọc cookie: phải gọi trong Suspense vì app bật cacheComponents). */
export async function getSession(): Promise<SessionUser | null> {
  return sessionFor(parseRole((await cookies()).get(ROLE_COOKIE)?.value));
}
