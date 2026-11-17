/**
 * DỮ LIỆU GIẢ LẬP (mock), chưa lấy từ backend.
 * Backend chưa có đăng nhập; khi có API thì thay file này bằng phiên đăng nhập thật.
 * Đặt NEXT_PUBLIC_DEMO_ROLE=learner để mở giao diện người học trong bản demo.
 */

import { mockReports } from "./reports";

export type Role = "teacher" | "learner";

export type SessionUser = {
  name: string;
  role: Role;
};

export const roleLabel: Record<Role, string> = {
  teacher: "Giáo viên",
  learner: "Người học",
};

export const mockTeacher: SessionUser = { name: "Trần Thu Hà", role: "teacher" };
export const mockLearner: SessionUser = { name: "Nguyễn Minh Anh", role: "learner" };

/** Người dùng đang đăng nhập; `null` là chưa đăng nhập. */
export const mockSession: SessionUser | null =
  process.env.NEXT_PUBLIC_DEMO_ROLE === "learner" ? mockLearner : mockTeacher;

/** Số câu bị báo sai đang chờ xử lý (badge ở thanh bên). */
export const mockReportCount = mockReports.length;
