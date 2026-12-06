"use client";

import { useCourse } from "@/components/course-shell";
import { PracticeQuizFlow } from "@/components/practice-quiz";

export default function CourseQuizPage() {
  const course = useCourse();
  return <PracticeQuizFlow courseId={course.id} />;
}
