import { PageHeader, PillLink } from "@/components/ui";

/** Người học hoặc người chưa đăng nhập mở màn của giáo viên. */
export function TeacherOnly({ title }: { title: string }) {
  return <PageHeader title={title} subtitle="Trang này dành cho giáo viên" aside={<PillLink href="/">Về Trang chủ</PillLink>} />;
}
