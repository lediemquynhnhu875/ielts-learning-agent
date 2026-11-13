import { Panel } from "@/components/ui";

/** Không đọc được dữ liệu sinh (backend tắt, chưa nhập synthetic_demo...): hiện nguyên thông điệp backend. */
export function DemoDataError({ message }: { message: string }) {
  return (
    <Panel title="Chưa đọc được dữ liệu từ PostgreSQL">
      <p role="alert" className="text-sm">
        {message}
      </p>
      <p className="mt-2 text-xs text-muted">
        Kiểm tra backend cổng 8000 và đã chạy <code>python scripts/import_synthetic.py</code>.
      </p>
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
