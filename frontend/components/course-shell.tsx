"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useSession } from "@/lib/session";
import { course as fetchCourse, type Course } from "@/lib/courses";
import { describeError } from "@/lib/api";
import { AppFrame, Notice, PageHeader, type Tab } from "@/components/shell";

const CourseContext = createContext<Course | null>(null);

export function useCourse(): Course {
  const value = useContext(CourseContext);
  if (!value) throw new Error("useCourse must be used inside CourseShell");
  return value;
}

/** Course header + tabs for one course; loads the course once and shares it with the pages. */
export function CourseShell({
  base,
  tabs,
  aside,
  children,
}: {
  base: "/ders" | "/hoca";
  tabs: { path: string; label: string }[];
  aside?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <AppFrame>
      <LoadedCourse base={base} tabs={tabs} aside={aside}>
        {children}
      </LoadedCourse>
    </AppFrame>
  );
}

function LoadedCourse({
  base,
  tabs,
  aside,
  children,
}: {
  base: string;
  tabs: { path: string; label: string }[];
  aside?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { courseId } = useParams<{ courseId: string }>();
  const { token, handleAuthError } = useSession();
  const [course, setCourse] = useState<Course | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchCourse(token(), courseId)
      .then(setCourse)
      .catch((e) => {
        handleAuthError(e);
        setError(describeError(e));
      });
  }, [courseId, token, handleAuthError]);

  if (error) {
    return (
      <main className="p-8">
        <Notice icon="alert">{error}</Notice>
      </main>
    );
  }
  if (!course) return <p className="p-8 text-muted">Ders yükleniyor…</p>;

  const root = `${base}/${course.id}`;
  const links: Tab[] = tabs.map((t) => ({
    href: t.path ? `${root}/${t.path}` : root,
    label: t.label,
    exact: !t.path,
  }));

  return (
    <CourseContext.Provider value={course}>
      <PageHeader eyebrow={`${course.code}, ${course.term}`} title={course.title} tabs={links} aside={aside} />
      {children}
    </CourseContext.Provider>
  );
}
