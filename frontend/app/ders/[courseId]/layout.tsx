import { CourseShell } from "@/components/course-shell";

const STUDENT_TABS = [
  { path: "", label: "Ana sayfa" },
  { path: "hocayla-ders", label: "Hocayla ders" },
  { path: "tutor", label: "AI Tutor" },
  { path: "quiz", label: "Quiz" },
  { path: "gelisim", label: "Gelişimim" },
];

export default function StudentCourseLayout({ children }: { children: React.ReactNode }) {
  return (
    <CourseShell base="/ders" tabs={STUDENT_TABS}>
      {children}
    </CourseShell>
  );
}
