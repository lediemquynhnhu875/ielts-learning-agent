import { mockLearner, mockTeacher, type SessionUser } from "@/mock-data/session";

/**
 * Vai trò demo lưu trong cookie (chưa có đăng nhập thật). Nút chuyển ở thanh bên đặt cookie này;
 * thiếu hoặc sai giá trị thì xem như người học.
 */
export const ROLE_COOKIE = "demo-role";
export const DEMO_ROLES = ["learner", "teacher", "guest"] as const;
export type DemoRole = (typeof DEMO_ROLES)[number];

export function parseRole(value: string | undefined): DemoRole {
  return DEMO_ROLES.includes(value as DemoRole) ? (value as DemoRole) : "learner";
}

export function sessionFor(role: DemoRole): SessionUser | null {
  return role === "teacher" ? mockTeacher : role === "guest" ? null : mockLearner;
}
