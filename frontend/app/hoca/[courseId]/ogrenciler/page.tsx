"use client";

import { useCallback, useEffect, useState } from "react";
import { useCourse } from "@/components/course-shell";
import { Notice, primaryButton, textLink } from "@/components/shell";
import { useSession } from "@/lib/session";
import { describeError } from "@/lib/api";
import { enroll, enrollErrorText, isUuid, students as listStudents, unenroll, type EnrolledStudent } from "@/lib/courses";

const dateFormat = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric" });

/**
 * H03: enrolled students. The enrollment API takes the student's portal user ID; there is no
 * student search endpoint yet, so the teacher pastes the ID the student sees on their profile.
 */
export default function StudentsPage() {
  const course = useCourse();
  const { token, handleAuthError } = useSession();
  const [list, setList] = useState<EnrolledStudent[] | null>(null);
  const [studentId, setStudentId] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fail = useCallback(
    (e: unknown) => {
      handleAuthError(e);
      setError(describeError(e));
    },
    [handleAuthError],
  );

  const load = useCallback(() => {
    listStudents(token(), course.id).then(setList).catch(fail);
  }, [token, course.id, fail]);

  useEffect(load, [load]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!isUuid(studentId) || busy) return;
    setBusy(true);
    setError(null);
    try {
      await enroll(token(), course.id, studentId.trim());
      setStudentId("");
      load();
    } catch (err) {
      handleAuthError(err);
      setError(enrollErrorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setBusy(true);
    setError(null);
    try {
      await unenroll(token(), course.id, id);
      setList((all) => all?.filter((s) => s.student_user_id !== id) ?? null);
    } catch (err) {
      fail(err);
    } finally {
      setConfirming(null);
      setBusy(false);
    }
  }

  const invalid = studentId.trim() !== "" && !isUuid(studentId);

  return (
    <main className="px-6 py-8 md:px-7">
      <h2 className="font-serif text-[38px] font-medium">Öğrenciler</h2>
      <p className="mt-1 text-ink-2">
        {list ? `${course.code} dersine kayıtlı ${list.length} öğrenci. ` : ""}Kayıtlı öğrenciler AI Tutor’u kullanabilir.
      </p>

      <form onSubmit={add} className="mt-6 flex max-w-[740px] flex-wrap gap-3">
        <label className="min-w-[280px] flex-1">
          <span className="sr-only">Öğrenci kimliği</span>
          <input
            value={studentId}
            onChange={(e) => setStudentId(e.target.value)}
            placeholder="Öğrenci kimliği (portal kullanıcı ID’si)"
            aria-invalid={invalid}
            className="h-12 w-full rounded-lg border border-border-strong bg-surface px-4 text-[15px] outline-none placeholder:text-muted focus:border-accent"
          />
        </label>
        <button type="submit" disabled={!isUuid(studentId) || busy} className={primaryButton}>
          Derse ekle
        </button>
      </form>
      <p className={`mt-2 text-[13px] ${invalid ? "text-accent" : "text-muted"}`}>
        {invalid
          ? "Kimlik biçimi geçersiz. Öğrencinin portal kullanıcı ID’sini olduğu gibi yapıştır."
          : "Yalnızca üniversite hesabı etkin ve öğrenci rolüne sahip kişiler eklenebilir."}
      </p>

      {error && (
        <div className="mt-6 max-w-[740px]">
          <Notice icon="alert">{error}</Notice>
        </div>
      )}

      {list === null && !error && <p className="mt-8 text-muted">Öğrenciler yükleniyor…</p>}
      {list?.length === 0 && <p className="mt-8 text-ink-2">Bu derse henüz öğrenci eklenmedi.</p>}
      {list && list.length > 0 && (
        <table className="mt-8 w-full text-left">
          <thead className="text-[13px] text-muted">
            <tr>
              <th className="py-2 font-semibold">Ad soyad</th>
              <th className="py-2 font-semibold">Kayıt tarihi</th>
              <th className="py-2">
                <span className="sr-only">İşlem</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border border-y border-border">
            {list.map((s) => (
              <tr key={s.student_user_id}>
                <td className="py-3.5 text-[15px] font-medium">{s.display_name}</td>
                <td className="py-3.5 text-sm text-ink-2">{dateFormat.format(new Date(s.enrolled_at))}</td>
                <td className="py-3.5 text-right">
                  {confirming === s.student_user_id ? (
                    <span className="inline-flex items-center gap-4 text-sm">
                      <span className="text-ink-2">Kayıttan çıkarılsın mı?</span>
                      <button disabled={busy} onClick={() => remove(s.student_user_id)} className={textLink}>
                        Evet, çıkar
                      </button>
                      <button onClick={() => setConfirming(null)} className="text-sm font-semibold text-muted hover:underline">
                        Vazgeç
                      </button>
                    </span>
                  ) : (
                    <button onClick={() => setConfirming(s.student_user_id)} className={textLink}>
                      Kayıttan çıkar
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
