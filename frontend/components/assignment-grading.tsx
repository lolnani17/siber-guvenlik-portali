"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Notice, primaryButton, textLink } from "@/components/shell";
import { ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import {
  aiSuggestionCodeText,
  aiSuggestionErrorText,
  approveGrade,
  assignmentErrorText,
  formatDateTime,
  getAiGradeSuggestion,
  getAssignment,
  listSubmissions,
  parsePoints,
  requestAiGradeSuggestion,
  saveGrade,
  type AiCriterionSuggestion,
  type AiGradeSuggestion,
  type Assignment,
  type RosterItem,
  type TeacherSubmission,
} from "@/lib/assignments";

type RosterStatus = "none" | TeacherSubmission["status"];
const STATUS_LABEL: Record<RosterStatus, string> = {
  none: "Teslim etmedi",
  submitted: "Teslim etti",
  pending_approval: "Onay bekliyor",
  approved: "Onaylandı",
};
const STATUS_CLASS: Record<RosterStatus, string> = {
  none: "bg-soft text-muted",
  submitted: "bg-surface text-ink-2 border border-border-strong",
  pending_approval: "bg-accent-soft text-accent",
  approved: "bg-stage text-white",
};
const rosterStatus = (item: RosterItem): RosterStatus => item.submission?.status ?? "none";

export function StatusChip({ status }: { status: RosterStatus }) {
  return (
    <span className={`inline-flex shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${STATUS_CLASS[status]}`}>
      {STATUS_LABEL[status]}
    </span>
  );
}

/** Teacher grading screen ("ödev kontrol ekranı"): roster on the left, submission and rubric form on the right. */
export function AssignmentGrading({ courseId, assignmentId }: { courseId: string; assignmentId: string }) {
  const { token, handleAuthError } = useSession();
  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [roster, setRoster] = useState<RosterItem[] | null>(null);
  const [aiEnabled, setAiEnabled] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([getAssignment(token(), courseId, assignmentId), listSubmissions(token(), courseId, assignmentId)])
      .then(([loaded, list]) => {
        if (!active) return;
        setAssignment(loaded);
        setRoster(list.items);
        setAiEnabled(list.ai_suggestions_enabled === true);
        const first = list.items.find((item) => item.submission) ?? list.items[0];
        setSelectedId(first?.student.user_id ?? null);
      })
      .catch((e) => {
        if (!active) return;
        handleAuthError(e);
        setError(assignmentErrorText(e));
      });
    return () => {
      active = false;
    };
  }, [token, courseId, assignmentId, handleAuthError]);

  const replace = useCallback((updated: RosterItem) => {
    setRoster((items) => items?.map((item) => (item.student.user_id === updated.student.user_id ? updated : item)) ?? null);
  }, []);

  if (error && !assignment) {
    return (
      <main className="p-6 md:px-7">
        <Notice icon="alert">{error}</Notice>
      </main>
    );
  }
  if (!assignment || !roster) return <main className="p-6 text-muted" role="status">Ödev ve teslimler yükleniyor…</main>;

  const selected = roster.find((item) => item.student.user_id === selectedId) ?? null;
  const submittedCount = roster.filter((item) => item.submission).length;

  return (
    <main className="px-6 py-7 md:px-7">
      <Link href={`/hoca/${courseId}/odevler`} className={textLink}>
        ← Ödevlere dön
      </Link>
      <div className="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 className="font-serif text-3xl font-medium">{assignment.title}</h2>
        <span className="text-sm text-muted">
          {assignment.status === "draft" ? "Taslak" : "Yayında"} · {assignment.max_points} puan
          {assignment.due_at ? ` · Son teslim ${formatDateTime(assignment.due_at)}` : " · Son teslim tarihi yok"}
        </span>
      </div>
      <div className="mt-4 max-w-[840px]">
        <Notice>Puanlar siz onaylayana kadar öğrenciye gösterilmez. Taslak puanı kaydettiğinizde öğrenci teslimini artık değiştiremez.</Notice>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
        <section aria-label="Öğrenci listesi" className="self-start rounded-xl border border-border bg-surface">
          <p className="border-b border-border px-4 py-3 text-sm text-muted">
            {roster.length} kayıtlı öğrenci · {submittedCount} teslim
          </p>
          {roster.length === 0 ? (
            <p className="px-4 py-4 text-sm text-muted">Bu derse henüz öğrenci kaydı yok.</p>
          ) : (
            <ul className="divide-y divide-border">
              {roster.map((item) => {
                const active = item.student.user_id === selectedId;
                return (
                  <li key={item.student.user_id}>
                    <button
                      type="button"
                      aria-current={active ? "true" : undefined}
                      onClick={() => setSelectedId(item.student.user_id)}
                      className={`flex w-full items-center gap-3 px-4 py-3 text-left text-[15px] ${active ? "bg-accent-soft font-semibold" : "hover:bg-soft"}`}
                    >
                      <span className="min-w-0 flex-1 truncate">{item.student.display_name}</span>
                      <StatusChip status={rosterStatus(item)} />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section aria-label="Teslim ve puanlama" className="min-w-0">
          {!selected ? (
            <p className="text-sm text-muted">Puanlamak için listeden bir öğrenci seçin.</p>
          ) : !selected.submission ? (
            <div className="rounded-xl border border-border bg-surface p-6">
              <h3 className="text-lg font-semibold">{selected.student.display_name}</h3>
              <p className="mt-2 text-ink-2">Teslim yok</p>
            </div>
          ) : (
            <SubmissionReview
              key={selected.submission.id}
              assignment={assignment}
              item={selected}
              submission={selected.submission}
              aiEnabled={aiEnabled}
              onUpdated={replace}
            />
          )}
        </section>
      </div>
    </main>
  );
}

type Row = { points: string; feedback: string };

function SubmissionReview({
  assignment,
  item,
  submission,
  aiEnabled,
  onUpdated,
}: {
  assignment: Assignment;
  item: RosterItem;
  submission: TeacherSubmission;
  aiEnabled: boolean;
  onUpdated: (item: RosterItem) => void;
}) {
  const { token, handleAuthError } = useSession();
  const grade = submission.grade;
  const [rows, setRows] = useState<Record<string, Row>>(() =>
    Object.fromEntries(
      assignment.rubric.map((criterion) => {
        const existing = grade?.criteria.find((c) => c.criterion_id === criterion.criterion_id);
        return [criterion.criterion_id, { points: existing ? String(existing.points) : "", feedback: existing?.feedback ?? "" }];
      }),
    ),
  );
  const [overall, setOverall] = useState(grade?.overall_feedback ?? "");
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<"save" | "approve" | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const approved = submission.status === "approved";
  const parsed = assignment.rubric.map((criterion) => parsePoints(rows[criterion.criterion_id]?.points ?? "", criterion.max_points));
  const allValid = parsed.every((points) => points !== null);
  const total = parsed.reduce<number>((sum, points) => sum + (points ?? 0), 0);
  const canApprove = submission.status === "pending_approval" && !dirty && busy === null;

  function update(id: string, patch: Partial<Row>) {
    setRows((all) => ({ ...all, [id]: { ...all[id]!, ...patch } }));
    setDirty(true);
    setSaved(false);
    setConfirming(false);
  }

  /** Copies only the suggested points into the editable form; feedback stays the teacher's own. Nothing is saved. */
  function applySuggestedPoints(criteria: readonly AiCriterionSuggestion[]) {
    setRows((all) => {
      const next = { ...all };
      for (const suggested of criteria) {
        const row = next[suggested.criterion_id];
        if (row) next[suggested.criterion_id] = { ...row, points: String(suggested.points) };
      }
      return next;
    });
    setDirty(true);
    setSaved(false);
    setConfirming(false);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!allValid || busy || approved) return;
    setBusy("save");
    setError(null);
    try {
      const updated = await saveGrade(token(), submission.id, {
        criteria: assignment.rubric.map((criterion, index) => ({
          criterion_id: criterion.criterion_id,
          points: parsed[index]!,
          feedback: rows[criterion.criterion_id]!.feedback.trim() || null,
        })),
        overall_feedback: overall.trim() || null,
      });
      setDirty(false);
      setSaved(true);
      onUpdated(updated);
    } catch (err) {
      handleAuthError(err);
      setError(assignmentErrorText(err));
    } finally {
      setBusy(null);
    }
  }

  async function approve() {
    setBusy("approve");
    setError(null);
    try {
      onUpdated(await approveGrade(token(), submission.id));
    } catch (err) {
      handleAuthError(err);
      setError(assignmentErrorText(err));
    } finally {
      setBusy(null);
      setConfirming(false);
    }
  }

  const fieldClass =
    "rounded-lg border border-border-strong bg-surface px-3 text-[15px] outline-none focus:border-accent disabled:bg-soft disabled:text-ink-2";

  return (
    <div className="space-y-5">
      <article className="rounded-xl border border-border bg-surface p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h3 className="text-lg font-semibold">{item.student.display_name}</h3>
          <StatusChip status={submission.status} />
        </div>
        <p className="mt-1 text-sm text-muted">
          Teslim: {formatDateTime(submission.submitted_at)}
          {submission.updated_at !== submission.submitted_at && ` · Son güncelleme: ${formatDateTime(submission.updated_at)}`}
        </p>
        <div
          aria-label="Teslim metni"
          className="mt-4 max-h-[520px] overflow-y-auto rounded-lg bg-soft p-4 font-serif text-[17px] leading-relaxed break-words whitespace-pre-wrap"
        >
          {submission.text}
        </div>
      </article>

      <form onSubmit={save} aria-label="Rubrik puanlama" className="rounded-xl border border-border bg-surface p-5">
        <div className="flex flex-wrap items-baseline gap-3">
          <h3 className="text-lg font-semibold">Rubrik puanlama</h3>
          <p className="ml-auto text-sm" aria-live="polite">
            Toplam: <span className="font-semibold" data-testid="grade-total">{total} / {assignment.max_points}</span>
          </p>
        </div>
        {approved ? (
          <p className="mt-2 text-sm font-semibold text-accent">
            Onaylandı · {grade?.approved_at ? formatDateTime(grade.approved_at) : ""} — öğrenci bu notu görüyor; artık değiştirilemez.
          </p>
        ) : (
          <p className="mt-2 text-sm text-muted">Öğrenci bu notu siz onaylayana kadar göremez.</p>
        )}

        <div className="mt-4 space-y-4">
          {assignment.rubric.map((criterion, index) => {
            const row = rows[criterion.criterion_id]!;
            const invalid = row.points.trim() !== "" && parsed[index] === null;
            return (
              <fieldset key={criterion.criterion_id} className="rounded-lg border border-border p-4">
                <legend className="px-1 text-sm font-semibold">{criterion.description}</legend>
                <div className="flex flex-wrap gap-3">
                  <label className="grid gap-1 text-sm">
                    <span className="text-muted">Puan (0–{criterion.max_points})</span>
                    <span className="flex items-center gap-2">
                      <input
                        type="number"
                        inputMode="numeric"
                        min={0}
                        max={criterion.max_points}
                        step={1}
                        value={row.points}
                        disabled={approved}
                        aria-invalid={invalid}
                        aria-label={`${criterion.description} puanı`}
                        onChange={(e) => update(criterion.criterion_id, { points: e.target.value })}
                        className={`h-10 w-24 ${fieldClass}`}
                      />
                      <span className="text-sm text-muted">/ {criterion.max_points}</span>
                    </span>
                  </label>
                  <label className="grid min-w-[220px] flex-1 gap-1 text-sm">
                    <span className="text-muted">Geri bildirim (isteğe bağlı)</span>
                    <textarea
                      rows={2}
                      value={row.feedback}
                      disabled={approved}
                      aria-label={`${criterion.description} geri bildirimi`}
                      onChange={(e) => update(criterion.criterion_id, { feedback: e.target.value })}
                      className={`py-2 ${fieldClass}`}
                    />
                  </label>
                </div>
                {invalid && <p className="mt-2 text-[13px] text-accent">0 ile {criterion.max_points} arasında bir tam sayı girin.</p>}
              </fieldset>
            );
          })}
          <label className="grid gap-1 text-sm">
            <span className="font-semibold">Genel geri bildirim (isteğe bağlı)</span>
            <textarea
              rows={3}
              value={overall}
              disabled={approved}
              onChange={(e) => {
                setOverall(e.target.value);
                setDirty(true);
                setSaved(false);
                setConfirming(false);
              }}
              className={`py-2 ${fieldClass}`}
            />
          </label>
        </div>

        {error && (
          <div className="mt-4">
            <Notice icon="alert">{error}</Notice>
          </div>
        )}

        {!approved && (
          <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-border pt-4">
            <button type="submit" className={primaryButton} disabled={!allValid || !dirty || busy !== null}>
              Taslak puanı kaydet
            </button>
            {confirming ? (
              <span className="inline-flex flex-wrap items-center gap-3 text-sm">
                <span className="text-ink-2">Not öğrenciye gösterilecek ve bir daha değiştirilemeyecek. Onaylıyor musunuz?</span>
                <button type="button" className={textLink} disabled={busy !== null} onClick={() => void approve()}>
                  Evet, onayla
                </button>
                <button type="button" className="text-sm font-semibold text-muted hover:underline" onClick={() => setConfirming(false)}>
                  Vazgeç
                </button>
              </span>
            ) : (
              <button
                type="button"
                className="inline-flex h-11 items-center rounded-lg border border-accent px-5 text-[15px] font-semibold text-accent hover:bg-accent-soft disabled:opacity-40"
                disabled={!canApprove}
                onClick={() => setConfirming(true)}
              >
                Notu onayla ve öğrenciye göster
              </button>
            )}
            {busy === "save" && <span role="status" className="text-sm text-muted">Kaydediliyor…</span>}
            {busy === "approve" && <span role="status" className="text-sm text-muted">Onaylanıyor…</span>}
            {saved && !busy && <span role="status" className="text-sm text-muted">Taslak puan kaydedildi. Öğrenci henüz göremez.</span>}
            {!allValid && <span className="text-sm text-muted">Kaydetmek için her kritere geçerli bir puan girin.</span>}
            {allValid && dirty && submission.status === "pending_approval" && (
              <span className="text-sm text-muted">Onaylamadan önce değişiklikleri kaydedin.</span>
            )}
          </div>
        )}
      </form>

      {aiEnabled && !approved && (
        <AiSuggestionPanel assignment={assignment} submissionId={submission.id} onApplyPoints={applySuggestedPoints} />
      )}
    </div>
  );
}

const secondaryButton =
  "inline-flex h-11 items-center rounded-lg border border-accent px-5 text-[15px] font-semibold text-accent hover:bg-accent-soft disabled:opacity-40";

/**
 * "Yapay zekâ önerisi": the latest AI rubric suggestion for one submission. It is advisory only —
 * kept apart from the teacher's form, never saved or approved here, and its rationale never
 * becomes teacher feedback. Mounted per submission, so one student's suggestion cannot leak to another.
 */
function AiSuggestionPanel({
  assignment,
  submissionId,
  onApplyPoints,
}: {
  assignment: Assignment;
  submissionId: string;
  onApplyPoints: (criteria: readonly AiCriterionSuggestion[]) => void;
}) {
  const { token, handleAuthError } = useSession();
  const [suggestion, setSuggestion] = useState<AiGradeSuggestion | null>(null);
  const [loading, setLoading] = useState(true);
  const [requesting, setRequesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryIn, setRetryIn] = useState(0);
  const [applied, setApplied] = useState(false);
  // Responses are only applied while this panel still shows the submission they were made for.
  const current = useRef<string | null>(null);
  const inFlight = useRef(false);

  useEffect(() => {
    current.current = submissionId;
    let active = true;
    // loading starts true; the panel remounts per submission (SubmissionReview is keyed by id).
    getAiGradeSuggestion(token(), submissionId)
      .then((latest) => {
        if (active && current.current === submissionId) setSuggestion(latest ?? null);
      })
      .catch((e) => {
        if (!active || current.current !== submissionId) return;
        handleAuthError(e);
        setError(aiSuggestionErrorText(e));
      })
      .finally(() => {
        if (active && current.current === submissionId) setLoading(false);
      });
    return () => {
      active = false;
      current.current = null;
    };
  }, [token, submissionId, handleAuthError]);

  useEffect(() => {
    if (retryIn <= 0) return;
    const timer = setTimeout(() => setRetryIn((seconds) => Math.max(0, seconds - 1)), 1000);
    return () => clearTimeout(timer);
  }, [retryIn]);

  async function requestSuggestion() {
    if (inFlight.current) return;
    inFlight.current = true;
    const forId = submissionId;
    setRequesting(true);
    setError(null);
    setRetryIn(0);
    setApplied(false);
    try {
      const created = await requestAiGradeSuggestion(token(), forId);
      if (current.current === forId) setSuggestion(created);
    } catch (err) {
      if (current.current !== forId) return;
      handleAuthError(err);
      setError(aiSuggestionErrorText(err));
      if (err instanceof ApiError && err.retryAfter && (err.code === "rate_limited" || err.code === "provider_rate_limited")) {
        setRetryIn(err.retryAfter);
      }
    } finally {
      inFlight.current = false;
      if (current.current === forId) setRequesting(false);
    }
  }

  const description = (criterionId: string) =>
    assignment.rubric.find((criterion) => criterion.criterion_id === criterionId)?.description ?? criterionId;
  const suggested = suggestion?.state === "suggested" && suggestion.criteria ? suggestion : null;
  const failed = suggestion?.state === "failed" ? suggestion : null;
  const buttonLabel = failed ? "Tekrar dene" : suggestion ? "Yeni öneri iste" : "AI önerisi iste";

  return (
    <section
      aria-label="Yapay zekâ önerisi"
      className="rounded-xl border-2 border-dashed border-border-strong bg-soft p-5"
    >
      <div className="flex flex-wrap items-baseline gap-3">
        <h3 className="text-lg font-semibold">Yapay zekâ önerisi</h3>
        <span className="rounded-full border border-border-strong bg-surface px-2.5 py-0.5 text-xs font-semibold text-ink-2">
          Not değildir
        </span>
      </div>
      <p className="mt-1 text-sm text-muted">
        Öneri kaydedilmez ve öğrenciye gösterilmez. Notu yalnızca siz kaydedip onaylayabilirsiniz.
      </p>

      {loading ? (
        <p role="status" className="mt-4 text-sm text-muted">Son öneri yükleniyor…</p>
      ) : suggested ? (
        <div className="mt-4 space-y-3" data-testid="ai-suggestion">
          <p className="text-sm font-semibold text-ink-2">{suggested.label}</p>
          <ul className="space-y-3">
            {suggested.criteria!.map((criterion) => (
              <li key={criterion.criterion_id} className="rounded-lg border border-border bg-surface p-4">
                <div className="flex flex-wrap items-baseline gap-3">
                  <span className="text-sm font-semibold">{description(criterion.criterion_id)}</span>
                  <span className="ml-auto text-sm" data-testid={`ai-points-${criterion.criterion_id}`}>
                    {criterion.points} / {criterion.max_points}
                  </span>
                </div>
                <p className="mt-2 text-sm text-ink-2">
                  <span className="font-semibold text-muted">Gerekçe: </span>
                  <span className="whitespace-pre-wrap">{criterion.rationale}</span>
                </p>
              </li>
            ))}
          </ul>
          <p className="text-sm">
            Önerilen toplam:{" "}
            <span className="font-semibold" data-testid="ai-total">
              {suggested.total_points ?? suggested.criteria!.reduce((sum, c) => sum + c.points, 0)} / {assignment.max_points}
            </span>
          </p>
          {suggested.overall_rationale && (
            <p className="text-sm text-ink-2">
              <span className="font-semibold text-muted">Genel gerekçe: </span>
              <span className="whitespace-pre-wrap">{suggested.overall_rationale}</span>
            </p>
          )}
          <p className="text-xs text-muted" data-testid="ai-meta">
            {[suggested.model, formatDateTime(suggested.created_at)].filter(Boolean).join(" · ")}
          </p>
          {suggested.stale && (
            <Notice icon="alert">Öğrenci metni bu öneriden sonra değişti; yeni öneri isteyin.</Notice>
          )}
        </div>
      ) : failed ? (
        <div className="mt-4 space-y-1">
          <p className="text-sm font-semibold text-accent">Son öneri başarısız oldu.</p>
          {aiSuggestionCodeText(failed.error_code) && (
            <p className="text-sm text-muted">{aiSuggestionCodeText(failed.error_code)}</p>
          )}
          <p className="text-xs text-muted">{failed.label}</p>
        </div>
      ) : (
        <p className="mt-4 text-sm text-muted">Bu teslim için henüz öneri istenmedi.</p>
      )}

      {error && (
        <div className="mt-4">
          <Notice icon="alert">
            {error}
            {retryIn > 0 && ` (${retryIn} sn sonra tekrar deneyebilirsiniz.)`}
          </Notice>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-border pt-4">
        <button
          type="button"
          className={secondaryButton}
          disabled={loading || requesting || retryIn > 0}
          onClick={() => void requestSuggestion()}
        >
          {buttonLabel}
        </button>
        {suggested && (
          <button
            type="button"
            className={secondaryButton}
            disabled={suggested.stale || requesting}
            onClick={() => {
              onApplyPoints(suggested.criteria!);
              setApplied(true);
            }}
          >
            Puanları forma aktar
          </button>
        )}
        {requesting && <span role="status" className="text-sm text-muted">Öneri hazırlanıyor…</span>}
        {applied && !requesting && (
          <span role="status" className="text-sm text-muted">
            Puanlar forma aktarıldı. Kontrol edip “Taslak puanı kaydet” ile kaydedin.
          </span>
        )}
      </div>
    </section>
  );
}
