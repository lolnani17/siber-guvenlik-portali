"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { useCourse } from "@/components/course-shell";
import { TutorChat } from "@/components/tutor-chat";
import { MODES } from "@/lib/tutor";

/** S04: source-backed AI tutor on the real tutor API. */
export default function TutorPage() {
  return (
    <Suspense>
      <Chat />
    </Suspense>
  );
}

// Other screens hand over a topic as ?mod=explain_topic&q=...
function Chat() {
  const course = useCourse();
  const params = useSearchParams();
  const mode = MODES.find((m) => m.value === params.get("mod"))?.value;
  const draft = params.get("q") ?? "";
  return <TutorChat key={`${course.id}-${mode}-${draft}`} courseId={course.id} initialMode={mode} initialDraft={draft} />;
}
