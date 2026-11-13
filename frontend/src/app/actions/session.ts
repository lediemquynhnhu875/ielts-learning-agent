"use server";

import { cookies } from "next/headers";
import { DEMO_ROLES, ROLE_COOKIE, type DemoRole } from "@/lib/session/role";

/** Đổi vai trò demo (nút ở thanh bên). Chỉ nhận giá trị trong danh sách; cookie giữ 1 năm. */
export async function setDemoRole(role: DemoRole): Promise<void> {
  if (!DEMO_ROLES.includes(role)) throw new Error("Vai trò không hợp lệ");
  (await cookies()).set(ROLE_COOKIE, role, { path: "/", sameSite: "lax", maxAge: 60 * 60 * 24 * 365 });
}
