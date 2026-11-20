import { Panel } from "@/components/ui";

const START_API = "PYTHONPATH=backend python -m uvicorn ielts_agent.api.main:app --host 127.0.0.1 --port 8000";

/** Nguyên nhân thường gặp theo mã lỗi, kèm lệnh sửa (chạy trong thư mục nhom-05). */
export function demoErrorHint(status: number): { cause: string; fix: string } {
  if (status === 0 || status === 502 || status === 504)
    return { cause: "Backend cổng 8000 chưa chạy hoặc không phản hồi.", fix: START_API };
  if (status === 404)
    return {
      cause: "Backend 8000 đang chạy bản cũ chưa có /api/demo (hoặc không có người học trong dữ liệu sinh).",
      fix: `Tắt tiến trình cổng 8000 rồi chạy lại: ${START_API}`,
    };
  if (status === 401)
    return { cause: "API_TOKEN của frontend/.env.local khác nhom-05/.env.", fix: "Đặt cùng API_TOKEN rồi khởi động lại backend 8000 và Next.js." };
  if (status === 503)
    return {
      cause: "PostgreSQL chưa chạy hoặc chưa nhập schema synthetic_demo.",
      fix: "docker compose up -d --wait && python scripts/import_synthetic.py",
    };
  return { cause: "Lỗi không xác định khi đọc PostgreSQL.", fix: "Xem log của backend 8000." };
}

/** Không đọc được dữ liệu sinh: hiện thông điệp backend, nguyên nhân và lệnh sửa. */
export function DemoDataError({ message, status }: { message: string; status: number }) {
  const hint = demoErrorHint(status);
  return (
    <Panel title="Chưa đọc được dữ liệu từ PostgreSQL">
      <p role="alert" className="text-sm font-semibold">
        {hint.cause}
      </p>
      <p className="mt-1 text-sm text-muted">
        Chi tiết: {message} {status > 0 && `(HTTP ${status})`}
      </p>
      <p className="mt-3 text-xs text-muted">Cách sửa, chạy trong thư mục nhom-05:</p>
      <code className="mt-1 block overflow-x-auto rounded-[12px] bg-navy-deep px-3 py-2 text-xs text-cream">{hint.fix}</code>
    </Panel>
  );
}

export function DemoSkeleton({ label }: { label: string }) {
  return <div aria-busy="true" aria-label={label} className="glass h-40 animate-pulse rounded-[32px] motion-reduce:animate-none" />;
}

/** Nhãn nguồn dữ liệu cho các khối đọc từ synthetic_demo. */
export function SyntheticSource({ learnerId }: { learnerId?: string }) {
  return (
    <span className="text-xs text-muted">
      Nguồn: PostgreSQL · synthetic_demo{learnerId ? ` · ${learnerId}` : ""} (người học giả lập)
    </span>
  );
}
