import { notFound } from "next/navigation";
import { Suspense } from "react";
import { TeacherOnly } from "@/components/teacher-only";
import { ReviewSession } from "@/features/reviews/review-session";
import { reviewCases } from "@/mock-data/reviews";
import { mockSession } from "@/mock-data/session";

export function generateStaticParams() {
  return reviewCases.map((c) => ({ id: c.id }));
}

/** Màn duyệt điểm (UC03). `params` đọc trong Suspense như các trang [id] khác. */
export default function Page({ params }: PageProps<"/reviews/[id]">) {
  if (mockSession?.role !== "teacher") return <TeacherOnly title="Duyệt điểm" />;
  return (
    <Suspense fallback={<div aria-busy="true" aria-label="Đang tải ca chấm" className="glass h-40 animate-pulse rounded-[32px] motion-reduce:animate-none" />}>
      <Review params={params} />
    </Suspense>
  );
}

async function Review({ params }: { params: PageProps<"/reviews/[id]">["params"] }) {
  const { id } = await params;
  const item = reviewCases.find((c) => c.id === id);
  if (!item) notFound();
  return <ReviewSession item={item} />;
}
