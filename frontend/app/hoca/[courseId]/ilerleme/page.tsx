"use client";

import { useCourse } from "@/components/course-shell";
import { TeacherProgressDashboard } from "@/components/progress-dashboard";

export default function TeacherProgressPage() {
  const course = useCourse();
  return <TeacherProgressDashboard courseId={course.id} />;
}
