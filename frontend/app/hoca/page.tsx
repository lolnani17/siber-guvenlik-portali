"use client";

import { useEffect, useState } from "react";
import { useSession } from "@/lib/session";
import { createCourse, createCourseErrorText, managedCourses, type Course, type NewCourse } from "@/lib/courses";
import { describeError } from "@/lib/api";
import { AppFrame, Notice, PageHeader, primaryButton } from "@/components/shell";
import { CourseCard } from "@/components/course-card";

/** H00: courses the teacher owns, plus a form to create one (POST /courses). */
export default function TeacherCourses() {
  return (
    <AppFrame>
      <TeacherCourseList />
    </AppFrame>
  );
}

const FIELDS: { key: keyof NewCourse; label: string; placeholder: string; max: number }[] = [
  { key: "code", label: "Ders kodu", placeholder: "BGT 401", max: 50 },
  { key: "term", label: "Dönem", placeholder: "Güz 2026", max: 50 },
  { key: "title", label: "Ders adı", placeholder: "Siber Güvenlik", max: 200 },
];

function TeacherCourseList() {
  const { profile, token, handleAuthError } = useSession();
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<NewCourse>({ code: "", term: "", title: "" });
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    managedCourses(token())
      .then(setCourses)
      .catch((e) => {
        handleAuthError(e);
        setError(describeError(e));
      });
  }, [token, handleAuthError]);

  const complete = FIELDS.every((f) => form[f.key].trim());

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!complete || saving) return;
    setSaving(true);
    setFormError(null);
    try {
      const created = await createCourse(token(), form);
      setCourses((all) => [created, ...(all ?? [])]);
      setForm({ code: "", term: "", title: "" });
    } catch (err) {
      handleAuthError(err);
      setFormError(createCourseErrorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader eyebrow={profile?.display_name ?? ""} title="Derslerim" />
      <main className="grid gap-10 px-6 py-8 md:px-7 lg:grid-cols-[minmax(0,720px)_minmax(0,536px)]">
        <section>
          <p className="text-ink-2">Yönettiğin dersler. Öğrenci kaydı ve ders özeti dersin içinden yapılır.</p>
          {error && (
            <div className="mt-6">
              <Notice icon="alert">{error}</Notice>
            </div>
          )}
          {!error && courses === null && <p className="mt-6 text-muted">Dersler yükleniyor…</p>}
          {courses?.length === 0 && <p className="mt-6 text-ink-2">Henüz dersin yok. Sağdaki formdan ilk dersini oluştur.</p>}
          <ul className="mt-6 space-y-4">
            {courses?.map((c) => (
              <li key={c.id}>
                <CourseCard course={c} href={`/hoca/${c.id}`} />
              </li>
            ))}
          </ul>
        </section>

        <form onSubmit={submit} className="self-start rounded-xl border border-border bg-surface p-7">
          <h2 className="font-serif text-[26px] font-medium">Yeni ders</h2>
          {FIELDS.map((f) => (
            <label key={f.key} className="mt-5 block">
              <span className="text-sm font-semibold text-ink-2">{f.label}</span>
              <input
                value={form[f.key]}
                onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                maxLength={f.max}
                placeholder={f.placeholder}
                className="mt-1.5 h-11 w-full rounded-lg border border-border-strong px-4 text-[15px] outline-none placeholder:text-muted focus:border-accent"
              />
            </label>
          ))}
          <p className="mt-4 text-[13px] text-muted">Dersi oluşturan kişi dersin sahibi olur.</p>
          {formError && (
            <div className="mt-4">
              <Notice icon="alert">{formError}</Notice>
            </div>
          )}
          <div className="mt-5 flex">
            <button type="submit" disabled={!complete || saving} className={`${primaryButton} ml-auto`}>
              {saving ? "Oluşturuluyor…" : "Dersi oluştur"}
            </button>
          </div>
        </form>
      </main>
    </>
  );
}
