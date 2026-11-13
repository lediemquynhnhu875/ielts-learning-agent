"use client";

import { usePathname } from "next/navigation";

const matches = (pathname: string, paths: string[]) =>
  paths.some((path) => pathname === path || (path !== "/" && pathname.startsWith(`${path}/`)));

/**
 * Nhãn nguồn dữ liệu trên các màn demo:
 * - Đọc PostgreSQL `synthetic_demo` (người học và bài làm sinh giả lập): trang chủ, Thống kê, Duyệt điểm, bài làm.
 * - Còn mock-data: các màn còn lại trong danh sách.
 */
export function DemoNotice() {
  const pathname = usePathname();
  if (matches(pathname, ["/", "/stats", "/reviews", "/history"])) {
    return (
      <aside className="mb-5 rounded-2xl border border-orange/40 bg-orange-light/70 px-4 py-3 text-sm text-navy-deep" aria-label="Nguồn dữ liệu demo">
        <strong>Dữ liệu sinh giả lập.</strong> Hồ sơ, band, bài làm và lỗi đọc từ PostgreSQL (schema synthetic_demo); không phải người học
        thật, band không phải điểm chuẩn của giáo viên. Mục ghi &quot;mẫu giả lập&quot; vẫn là dữ liệu mẫu.
        {pathname.startsWith("/reviews") && <> Quyết định duyệt chưa ghi vào cơ sở dữ liệu.</>}
      </aside>
    );
  }
  if (!matches(pathname, ["/reports", "/placement", "/settings", "/login", "/register"])) return null;
  return (
    <aside className="mb-5 rounded-2xl border border-orange/40 bg-orange-light/70 px-4 py-3 text-sm text-navy-deep" aria-label="Nguồn dữ liệu demo">
      <strong>Dữ liệu giả lập.</strong> Trang này minh họa giao diện; dữ liệu chưa kết nối API thật.
    </aside>
  );
}
