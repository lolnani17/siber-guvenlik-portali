import { CourseShell } from "@/components/course-shell";

const TEACHER_TABS = [
  { path: "ogrenciler", label: "Öğrenciler" },
  { path: "odevler", label: "Ödevler" },
  { path: "ilerleme", label: "İlerleme" },
];

export default function TeacherCourseLayout({ children }: { children: React.ReactNode }) {
  return (
    <CourseShell base="/hoca" tabs={TEACHER_TABS} aside={<p className="text-sm font-semibold">Öğretmen görünümü</p>}>
      {children}
    </CourseShell>
  );
}
