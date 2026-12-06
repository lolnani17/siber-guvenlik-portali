"use client";

import { useCourse } from "@/components/course-shell";
import { StudentProgressDashboard } from "@/components/progress-dashboard";

export default function StudentProgressPage() {
  const course = useCourse();
  return <StudentProgressDashboard courseId={course.id} />;
}
