"use client";

import { useCourse } from "@/components/course-shell";
import { TeacherAssignments } from "@/components/teacher-assignments";

export default function TeacherAssignmentsPage() {
  const course = useCourse();
  return <TeacherAssignments courseId={course.id} />;
}
