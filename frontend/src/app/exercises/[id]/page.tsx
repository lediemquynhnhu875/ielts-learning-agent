import { notFound } from "next/navigation";
import { PagePlaceholder } from "@/components/page-placeholder";
import { ReadingListeningDetail } from "@/features/exercise-detail/reading-listening-detail";
import { SpeakingDetail } from "@/features/exercise-detail/speaking-detail";
import { WritingDetail } from "@/features/exercise-detail/writing-detail";
import { readingListeningExercises } from "@/mock-data/reading-listening";
import { mockSession } from "@/mock-data/session";
import { speakingExercises } from "@/mock-data/speaking";
import { writingExercises } from "@/mock-data/writing";

export function generateStaticParams() {
  return [...readingListeningExercises, ...writingExercises, ...speakingExercises].map((item) => ({ id: item.id }));
}

export default async function Page({ params }: PageProps<"/exercises/[id]">) {
  const { id } = await params;
  const readingListening = readingListeningExercises.find((item) => item.id === id);
  const writing = writingExercises.find((item) => item.id === id);
  const speaking = speakingExercises.find((item) => item.id === id);
  if (!readingListening && !writing && !speaking) notFound();

  // Trang chi tiết có đáp án, bằng chứng, kết quả kiểm chứng: chỉ dành cho quản trị.
  // Trang làm bài của người học nằm ngoài phạm vi #18.
  if (mockSession?.role !== "teacher") return <PagePlaceholder title="Làm bài" />;

  if (readingListening) return <ReadingListeningDetail exercise={readingListening} />;
  if (writing) return <WritingDetail exercise={writing} />;
  return <SpeakingDetail exercise={speaking!} />;
}
