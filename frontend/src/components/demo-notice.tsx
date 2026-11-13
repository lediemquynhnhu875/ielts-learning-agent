"use client";

import { usePathname } from "next/navigation";

/** Màn còn đọc mock-data. Các màn đọc PostgreSQL (trang chủ, Thống kê, Duyệt điểm, bài làm) tự ghi nguồn dữ liệu trong trang. */
const MOCKED = ["/reports", "/placement", "/settings", "/login", "/register"];

/** Nhãn thông tin (không phải cảnh báo) cho màn còn dùng dữ liệu mẫu. */
export function DemoNotice() {
  const pathname = usePathname();
  if (!MOCKED.some((path) => pathname === path || pathname.startsWith(`${path}/`))) return null;
  return (
    <p className="mb-4 px-2 text-xs text-muted" aria-label="Nguồn dữ liệu demo">
      Dữ liệu mẫu: màn này minh họa giao diện, chưa kết nối API thật.
    </p>
  );
}
