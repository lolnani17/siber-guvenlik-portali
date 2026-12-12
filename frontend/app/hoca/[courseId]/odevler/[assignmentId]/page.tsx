"use client";

import { useParams } from "next/navigation";
import { useCourse } from "@/components/course-shell";
import { AssignmentGrading } from "@/components/assignment-grading";

export default function AssignmentGradingPage() {
  const course = useCourse();
  const { assignmentId } = useParams<{ assignmentId: string }>();
  return <AssignmentGrading courseId={course.id} assignmentId={assignmentId} />;
}
