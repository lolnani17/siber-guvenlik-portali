import { CourseShell } from "@/components/course-shell";

const STUDENT_TABS = [
  { path: "tutor", label: "AI Tutor" },
  { path: "quiz", label: "Quiz" },
  { path: "odevler", label: "Ödevler" },
  { path: "ilerleme", label: "İlerleme" },
];

export default function StudentCourseLayout({ children }: { children: React.ReactNode }) {
  return (
    <CourseShell base="/ders" tabs={STUDENT_TABS}>
      {children}
    </CourseShell>
  );
}
