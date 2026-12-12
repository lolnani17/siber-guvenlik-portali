"use client";

import { useCourse } from "@/components/course-shell";
import { StudentAssignments } from "@/components/student-assignments";

export default function StudentAssignmentsPage() {
  const course = useCourse();
  return <StudentAssignments courseId={course.id} />;
}
