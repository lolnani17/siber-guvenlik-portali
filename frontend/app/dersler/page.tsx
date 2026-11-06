"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useSession } from "@/lib/session";
import { enrolledCourses, type Course } from "@/lib/courses";
import { describeError } from "@/lib/api";
import { AppFrame, Notice, PageHeader, textLink } from "@/components/shell";
import { CourseCard } from "@/components/course-card";

/** S00: the student's enrolled courses; a single course opens directly. */
export default function StudentCourses() {
  return (
    <AppFrame>
      <CourseList />
    </AppFrame>
  );
}

function CourseList() {
  const { profile, token, signOut, handleAuthError } = useSession();
  const router = useRouter();
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    enrolledCourses(token())
      .then((list) => {
        if (list.length === 1) router.replace(`/ders/${list[0]!.id}`);
        else setCourses(list);
      })
      .catch((e) => {
        handleAuthError(e);
        setError(describeError(e));
      });
  }, [token, router, handleAuthError]);

  return (
    <>
      <PageHeader eyebrow={profile?.display_name ?? ""} title="Derslerin" />
      <main className="max-w-[880px] px-6 py-8 md:px-7">
        {error && <Notice icon="alert">{error}</Notice>}
        {!error && courses === null && <p className="text-muted">Dersler yükleniyor…</p>}
        {courses?.length === 0 && (
          <div className="pt-6">
            <p className="font-serif text-2xl font-medium">Kayıtlı olduğun bir ders yok.</p>
            <p className="mt-2 max-w-[520px] text-ink-2">
              Derse kaydını dersin hocası yapar. Hocana aşağıdaki portal kimliğini ilet; kaydın
              yapıldıysa sayfayı yenile.
            </p>
            {profile && (
              <p className="mt-4 inline-block rounded-lg border border-border bg-surface px-4 py-2 font-mono text-sm select-all">
                {profile.id}
              </p>
            )}
            <br />
            <button onClick={signOut} className={`${textLink} mt-4`}>
              Çıkış yap
            </button>
          </div>
        )}
        {courses && courses.length > 0 && (
          <>
            <p className="text-ink-2">
              Bir derse girdiğinde AI Tutor yalnızca o dersin kaynaklarını kullanır.
            </p>
            <ul className="mt-6 space-y-4">
              {courses.map((c) => (
                <li key={c.id}>
                  <CourseCard course={c} href={`/ders/${c.id}`} />
                </li>
              ))}
            </ul>
          </>
        )}
      </main>
    </>
  );
}
