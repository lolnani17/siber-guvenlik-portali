"use client";

import { useEffect, useRef, useState } from "react";
import { Notice, primaryButton, textLink } from "@/components/shell";
import { useSession } from "@/lib/session";
import { ApiError } from "@/lib/api";
import {
  SUBMISSION_MAX_LENGTH,
  assignmentErrorText,
  formatDateTime,
  getMySubmission,
  listAssignments,
  submitMySubmission,
  type Assignment,
  type StudentSubmission,
  type StudentSubmissionStatus,
} from "@/lib/assignments";

const STATUS_LABEL: Record<StudentSubmissionStatus, string> = {
  not_submitted: "Teslim edilmedi",
  submitted: "Teslim edildi",
  graded: "Notlandı",
};
const count = new Intl.NumberFormat("tr-TR");

/** Student assignment list and the selected assignment's submission/grade view. */
export function StudentAssignments({ courseId }: { courseId: string }) {
  const { token, handleAuthError } = useSession();
  const [items, setItems] = useState<Assignment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    listAssignments(token(), courseId)
      .then((list) => active && setItems(list.items.filter((a) => a.status === "published")))
      .catch((e) => {
        if (!active) return;
        handleAuthError(e);
        setError(assignmentErrorText(e));
      });
    return () => {
      active = false;
    };
  }, [token, courseId, handleAuthError]);

  const selected = items?.find((a) => a.id === selectedId) ?? null;

  if (selected) {
    return (
      <AssignmentDetail
        key={selected.id}
        assignment={selected}
        onBack={() => setSelectedId(null)}
        onStatus={(status) =>
          setItems((all) => all?.map((a) => (a.id === selected.id ? { ...a, submission_status: status } : a)) ?? null)
        }
      />
    );
  }

  return (
    <main className="mx-auto w-full max-w-[840px] px-6 py-8 md:px-7">
      <h2 className="font-serif text-[38px] font-medium">Ödevler</h2>
      <p className="mt-1 text-ink-2">Hocanın yayımladığı ödevler. Notun, hocan onayladıktan sonra burada görünür.</p>
      {error && (
        <div className="mt-6">
          <Notice icon="alert">{error}</Notice>
        </div>
      )}
      {items === null && !error && <p role="status" className="mt-8 text-muted">Ödevler yükleniyor…</p>}
      {items?.length === 0 && <p className="mt-8 text-ink-2">Bu derste henüz yayımlanmış ödev yok.</p>}
      {items && items.length > 0 && (
        <ul className="mt-8 divide-y divide-border rounded-xl border border-border bg-surface">
          {items.map((a) => {
            const status = a.submission_status ?? "not_submitted";
            return (
              <li key={a.id}>
                <button type="button" onClick={() => setSelectedId(a.id)} className="flex w-full flex-wrap items-center gap-3 px-5 py-4 text-left hover:bg-soft">
                  <span className="min-w-[200px] flex-1">
                    <span className="block text-[17px] font-semibold">{a.title}</span>
                    <span className="mt-1 block text-sm text-muted">
                      {a.due_at ? `Son teslim: ${formatDateTime(a.due_at)}` : "Son teslim tarihi yok"} · {a.max_points} puan
                    </span>
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${status === "graded" ? "bg-stage text-white" : status === "submitted" ? "bg-accent-soft text-accent" : "bg-soft text-muted"}`}
                  >
                    {STATUS_LABEL[status]}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}

function AssignmentDetail({
  assignment,
  onBack,
  onStatus,
}: {
  assignment: Assignment;
  onBack: () => void;
  onStatus: (status: StudentSubmissionStatus) => void;
}) {
  const { token, handleAuthError } = useSession();
  const [submission, setSubmission] = useState<StudentSubmission | null | undefined>(undefined);
  const [text, setText] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [locked, setLocked] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [now] = useState(() => Date.now());
  // Same text retried after a network error reuses the id; any other submit gets a fresh one.
  const pending = useRef<{ text: string; id: string } | null>(null);

  useEffect(() => {
    let active = true;
    getMySubmission(token(), assignment.id)
      .then((own) => {
        if (!active) return;
        setSubmission(own);
        setText(own?.text ?? "");
      })
      .catch((e) => {
        if (!active) return;
        handleAuthError(e);
        setLoadError(assignmentErrorText(e));
      });
    return () => {
      active = false;
    };
  }, [token, assignment.id, handleAuthError]);

  const deadlinePassed = assignment.due_at !== null && new Date(assignment.due_at).getTime() <= now;
  const graded = submission?.status === "graded";
  const readOnlyReason = graded
    ? "Ödevin notlandı; teslim artık değiştirilemez."
    : locked ?? (deadlinePassed ? "Son teslim tarihi geçti; teslim artık değiştirilemez." : null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || readOnlyReason || !text.trim() || text.length > SUBMISSION_MAX_LENGTH) return;
    const id = pending.current?.text === text ? pending.current.id : crypto.randomUUID();
    pending.current = { text, id };
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const result = await submitMySubmission(token(), assignment.id, id, text);
      pending.current = null;
      setSubmission(result);
      setText(result.text);
      setSaved(true);
      onStatus(result.status);
    } catch (err) {
      handleAuthError(err);
      const code = err instanceof ApiError ? err.code : null;
      // Only an unknown outcome (network) may be retried with the same id.
      if (code !== "network_error") pending.current = null;
      if (code === "deadline_passed" || code === "submission_locked") setLocked(assignmentErrorText(err));
      setError(assignmentErrorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-[840px] px-6 py-8 md:px-7">
      <button type="button" className={textLink} onClick={onBack}>
        ← Ödevlere dön
      </button>
      <h2 className="mt-3 font-serif text-3xl font-medium">{assignment.title}</h2>
      <p className="mt-1 text-sm text-muted">
        {assignment.due_at ? `Son teslim: ${formatDateTime(assignment.due_at)}` : "Son teslim tarihi yok"} · {assignment.max_points} puan
      </p>

      <section className="mt-6 rounded-xl border border-border bg-surface p-5">
        <h3 className="text-lg font-semibold">Yönerge</h3>
        <div className="mt-2 text-[15px] leading-relaxed break-words whitespace-pre-wrap">{assignment.instructions}</div>
        <h3 className="mt-5 text-lg font-semibold">Değerlendirme ölçütleri</h3>
        <ul className="mt-2 divide-y divide-border text-[15px]">
          {assignment.rubric.map((c) => (
            <li key={c.criterion_id} className="flex justify-between gap-4 py-2">
              <span>{c.description}</span>
              <span className="shrink-0 text-muted">{c.max_points} puan</span>
            </li>
          ))}
        </ul>
      </section>

      {loadError && (
        <div className="mt-6">
          <Notice icon="alert">{loadError}</Notice>
        </div>
      )}
      {submission === undefined && !loadError && <p role="status" className="mt-6 text-muted">Teslimin yükleniyor…</p>}

      {submission?.grade && graded && <GradeView assignment={assignment} submission={submission} />}

      {submission !== undefined && !loadError && (
        <form onSubmit={submit} aria-label="Ödev teslimi" className="mt-6 rounded-xl border border-border bg-surface p-5">
          <div className="flex flex-wrap items-baseline gap-3">
            <h3 className="text-lg font-semibold">Teslimin</h3>
            {submission && (
              <span className="text-sm text-muted">
                Teslim: {formatDateTime(submission.submitted_at)}
                {submission.updated_at !== submission.submitted_at && ` · Güncelleme: ${formatDateTime(submission.updated_at)}`}
              </span>
            )}
          </div>
          {readOnlyReason && (
            <div className="mt-3">
              <Notice>{readOnlyReason}</Notice>
            </div>
          )}
          <label className="mt-3 block">
            <span className="sr-only">Teslim metni</span>
            <textarea
              value={text}
              rows={14}
              maxLength={SUBMISSION_MAX_LENGTH}
              readOnly={readOnlyReason !== null}
              onChange={(e) => {
                setText(e.target.value);
                setSaved(false);
              }}
              placeholder={readOnlyReason ? "" : "Cevabını buraya yaz."}
              className="w-full rounded-lg border border-border-strong bg-surface p-3 font-serif text-[17px] leading-relaxed outline-none read-only:bg-soft focus:border-accent"
            />
          </label>
          <p className="mt-1 text-right text-[13px] text-muted">
            {count.format(text.length)} / {count.format(SUBMISSION_MAX_LENGTH)} karakter
          </p>
          {error && (
            <div className="mt-3">
              <Notice icon="alert">{error}</Notice>
            </div>
          )}
          {!readOnlyReason && (
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button type="submit" className={primaryButton} disabled={busy || !text.trim() || (submission !== null && text === submission.text)}>
                {submission ? "Teslimi güncelle" : "Teslim et"}
              </button>
              {busy && <span role="status" className="text-sm text-muted">Gönderiliyor…</span>}
              {saved && !busy && <span role="status" className="text-sm text-muted">Teslimin kaydedildi.</span>}
              <span className="text-[13px] text-muted">Hocan puanlamaya başlayana ve son teslim tarihi geçene kadar teslimini güncelleyebilirsin.</span>
            </div>
          )}
        </form>
      )}
    </main>
  );
}

function GradeView({ assignment, submission }: { assignment: Assignment; submission: StudentSubmission }) {
  const grade = submission.grade!;
  const description = (id: string) => assignment.rubric.find((c) => c.criterion_id === id)?.description ?? id;
  return (
    <section aria-label="Notun" className="mt-6 rounded-xl border border-border bg-surface p-5">
      <div className="flex flex-wrap items-baseline gap-3">
        <h3 className="text-lg font-semibold">Notun</h3>
        <span className="ml-auto text-2xl font-semibold" data-testid="student-grade-total">
          {grade.total_points} / {grade.max_points}
        </span>
      </div>
      {grade.approved_at && <p className="text-sm text-muted">Onaylandı · {formatDateTime(grade.approved_at)}</p>}
      <ul className="mt-3 divide-y divide-border">
        {grade.criteria.map((c) => (
          <li key={c.criterion_id} className="py-3">
            <div className="flex justify-between gap-4 text-[15px]">
              <span className="font-medium">{description(c.criterion_id)}</span>
              <span className="shrink-0">
                {c.points} / {c.max_points}
              </span>
            </div>
            {c.feedback && <p className="mt-1 text-sm whitespace-pre-wrap text-ink-2">{c.feedback}</p>}
          </li>
        ))}
      </ul>
      {grade.overall_feedback && (
        <div className="mt-3 rounded-lg bg-soft p-4">
          <p className="text-sm font-semibold">Genel geri bildirim</p>
          <p className="mt-1 text-[15px] whitespace-pre-wrap text-ink-2">{grade.overall_feedback}</p>
        </div>
      )}
    </section>
  );
}
