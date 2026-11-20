/**
 * DỮ LIỆU GIẢ LẬP (mock), chưa lấy từ backend.
 * Backend chưa có đăng nhập; khi có API thì thay file này bằng phiên đăng nhập thật.
 * Vai trò đang xem lấy từ cookie `demo-role` (nút "Xem với vai trò" ở thanh bên), xem `src/lib/session`.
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

/** Số câu bị báo sai đang chờ xử lý (badge ở thanh bên). */
export const mockReportCount = mockReports.length;
