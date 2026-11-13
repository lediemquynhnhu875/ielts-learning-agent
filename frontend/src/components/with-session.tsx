import { Suspense, type ReactNode } from "react";
import type { SessionUser } from "@/mock-data/session";
import { getSession } from "@/lib/session/server";

type Render = (user: SessionUser | null) => ReactNode;

/** Đọc vai trò từ cookie trong Suspense rồi render theo vai trò. */
export function WithSession({ children, fallback = null }: { children: Render; fallback?: ReactNode }) {
  return (
    <Suspense fallback={fallback}>
      <Resolve render={children} />
    </Suspense>
  );
}

async function Resolve({ render }: { render: Render }) {
  return render(await getSession());
}
