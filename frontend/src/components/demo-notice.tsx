"use client";

import { usePathname } from "next/navigation";

/** Label only screens whose primary data still comes from mock-data. */
export function DemoNotice() {
  const pathname = usePathname();
  const mocked = ["/", "/stats", "/reviews", "/reports", "/placement", "/settings", "/login", "/register"];
  if (!mocked.some((path) => pathname === path || (path !== "/" && pathname.startsWith(`${path}/`)))) return null;
  return (
    <aside className="mb-5 rounded-2xl border border-orange/40 bg-orange-light/70 px-4 py-3 text-sm text-navy-deep" aria-label="Nguồn dữ liệu demo">
      <strong>Dữ liệu giả lập.</strong> Trang này minh họa giao diện; thống kê, kế hoạch và thao tác duyệt chưa kết nối API thật.
      {pathname.startsWith("/reviews") && (
        <> Luồng giáo viên duyệt Speaking thật nằm tại <a className="font-semibold underline" href="http://127.0.0.1:8010/exam" target="_blank" rel="noreferrer">Speaking Exam (cổng 8010)</a>.</>
      )}
    </aside>
  );
}
