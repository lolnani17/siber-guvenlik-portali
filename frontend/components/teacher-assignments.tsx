"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Notice, primaryButton, textLink } from "@/components/shell";
import { useSession } from "@/lib/session";
import {
  CRITERION_MAX_POINTS,
  RUBRIC_MAX_ROWS,
  RUBRIC_MIN_ROWS,
  assignCriterionIds,
  assignmentErrorText,
  createAssignment,
  formatDateTime,
  isoToLocalInput,
  listAssignments,
  localInputToIso,
  publishAssignment,
  rubricTotal,
  updateAssignment,
  type Assignment,
  type AssignmentInput,
} from "@/lib/assignments";

const inputClass =
  "w-full rounded-lg border border-border-strong bg-surface px-3 text-[15px] font-normal outline-none placeholder:text-muted focus:border-accent";

/** Teacher assignment list: counts per assignment, create/edit drafts, publish with confirmation. */
export function TeacherAssignments({ courseId }: { courseId: string }) {
  const { token, handleAuthError } = useSession();
  const [items, setItems] = useState<Assignment[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Assignment | "new" | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    listAssignments(token(), courseId)
      .then((list) => active && setItems(list.items))
      .catch((e) => {
        if (!active) return;
        handleAuthError(e);
        setError(assignmentErrorText(e));
      });
    return () => {
      active = false;
    };
  }, [token, courseId, handleAuthError]);

  const upsert = useCallback((saved: Assignment) => {
    setItems((all) => {
      const list = all ?? [];
      return list.some((a) => a.id === saved.id) ? list.map((a) => (a.id === saved.id ? saved : a)) : [saved, ...list];
    });
  }, []);

  async function publish(id: string) {
    setBusy(true);
    setError(null);
    try {
      upsert(await publishAssignment(token(), courseId, id));
    } catch (e) {
      handleAuthError(e);
      setError(assignmentErrorText(e));
    } finally {
      setBusy(false);
      setConfirming(null);
    }
  }

  return (
    <main className="px-6 py-8 md:px-7">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h2 className="font-serif text-[38px] font-medium">Ödevler</h2>
          <p className="mt-1 text-ink-2">Taslak ödevler yalnızca size görünür. Yayımlanan ödevleri kayıtlı öğrenciler görür ve teslim eder.</p>
        </div>
        {editing === null && (
          <button type="button" className={`ml-auto ${primaryButton}`} onClick={() => setEditing("new")}>
            Yeni ödev
          </button>
        )}
      </div>

      {editing !== null && (
        <AssignmentForm
          key={editing === "new" ? "new" : editing.id}
          courseId={courseId}
          initial={editing === "new" ? null : editing}
          onSaved={(saved) => {
            upsert(saved);
            setEditing(null);
          }}
          onCancel={() => setEditing(null)}
        />
      )}

      {error && (
        <div className="mt-6 max-w-[840px]">
          <Notice icon="alert">{error}</Notice>
        </div>
      )}

      {items === null && !error && <p role="status" className="mt-8 text-muted">Ödevler yükleniyor…</p>}
      {items?.length === 0 && <p className="mt-8 text-ink-2">Bu derste henüz ödev yok.</p>}
      {items && items.length > 0 && (
        <ul className="mt-8 divide-y divide-border rounded-xl border border-border bg-surface">
          {items.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-4">
              <div className="min-w-[240px] flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link href={`/hoca/${courseId}/odevler/${a.id}`} className="text-[17px] font-semibold hover:underline">
                    {a.title}
                  </Link>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${a.status === "draft" ? "bg-soft text-muted" : "bg-accent-soft text-accent"}`}
                  >
                    {a.status === "draft" ? "Taslak" : "Yayında"}
                  </span>
                </div>
                <p className="mt-1 text-sm text-muted">
                  {a.due_at ? `Son teslim: ${formatDateTime(a.due_at)}` : "Son teslim tarihi yok"} · {a.max_points} puan
                </p>
                {a.counts && (
                  <p className="mt-1 text-sm text-ink-2">
                    {a.counts.submitted}/{a.counts.students} teslim, {a.counts.pending_approval} onay bekliyor, {a.counts.approved} onaylandı
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-4">
                {a.status === "draft" &&
                  (confirming === a.id ? (
                    <span className="inline-flex flex-wrap items-center gap-3 text-sm">
                      <span className="text-ink-2">Yayımlandıktan sonra öğrenciler görür; rubrik ilk teslimden sonra değiştirilemez.</span>
                      <button type="button" className={textLink} disabled={busy} onClick={() => void publish(a.id)}>
                        Evet, yayımla
                      </button>
                      <button type="button" className="text-sm font-semibold text-muted hover:underline" onClick={() => setConfirming(null)}>
                        Vazgeç
                      </button>
                    </span>
                  ) : (
                    <>
                      <button type="button" className={textLink} onClick={() => setEditing(a)}>
                        Düzenle
                      </button>
                      <button type="button" className={textLink} onClick={() => setConfirming(a.id)}>
                        Yayımla
                      </button>
                    </>
                  ))}
                <Link href={`/hoca/${courseId}/odevler/${a.id}`} className={textLink}>
                  Teslimleri kontrol et
                </Link>
              </div>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}

type RubricRow = { key: number; criterion_id: string; description: string; max_points: string };
let rowKey = 0;
const newRow = (): RubricRow => ({ key: ++rowKey, criterion_id: "", description: "", max_points: "10" });
const parseMax = (value: string) => (/^\d+$/.test(value) ? Number(value) : NaN);

function AssignmentForm({
  courseId,
  initial,
  onSaved,
  onCancel,
}: {
  courseId: string;
  initial: Assignment | null;
  onSaved: (a: Assignment) => void;
  onCancel: () => void;
}) {
  const { token, handleAuthError } = useSession();
  const [title, setTitle] = useState(initial?.title ?? "");
  const [instructions, setInstructions] = useState(initial?.instructions ?? "");
  const [due, setDue] = useState(isoToLocalInput(initial?.due_at ?? null));
  const [rows, setRows] = useState<RubricRow[]>(() =>
    initial
      ? initial.rubric.map((c) => ({ key: ++rowKey, criterion_id: c.criterion_id, description: c.description, max_points: String(c.max_points) }))
      : [newRow()],
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const rowErrors = rows.map((row) => {
    const max = parseMax(row.max_points);
    if (!row.description.trim()) return "Açıklama gerekli.";
    if (row.description.trim().length > 500) return "Açıklama en fazla 500 karakter olabilir.";
    if (!(max >= 1 && max <= CRITERION_MAX_POINTS)) return `Puan 1 ile ${CRITERION_MAX_POINTS} arasında bir tam sayı olmalı.`;
    return null;
  });
  const total = rubricTotal(rows.map((row) => ({ max_points: parseMax(row.max_points) })));
  const valid =
    title.trim() !== "" &&
    instructions.trim() !== "" &&
    rows.length >= RUBRIC_MIN_ROWS &&
    rows.length <= RUBRIC_MAX_ROWS &&
    rowErrors.every((e) => e === null);

  const change = (key: number, patch: Partial<RubricRow>) =>
    setRows((all) => all.map((row) => (row.key === key ? { ...row, ...patch } : row)));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!valid || busy) return;
    const ids = assignCriterionIds(rows);
    const input: AssignmentInput = {
      title: title.trim(),
      instructions: instructions.trim(),
      due_at: localInputToIso(due),
      rubric: rows.map((row, i) => ({ criterion_id: ids[i]!, description: row.description.trim(), max_points: parseMax(row.max_points) })),
    };
    setBusy(true);
    setError(null);
    try {
      onSaved(initial ? await updateAssignment(token(), courseId, initial.id, input) : await createAssignment(token(), courseId, input));
    } catch (err) {
      handleAuthError(err);
      setError(assignmentErrorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label={initial ? "Ödevi düzenle" : "Yeni ödev"} className="mt-6 max-w-[840px] rounded-xl border border-border bg-surface p-6">
      <h3 className="font-serif text-2xl font-medium">{initial ? "Taslak ödevi düzenle" : "Yeni ödev"}</h3>
      <div className="mt-5 grid gap-5">
        <label className="grid gap-2 text-sm font-semibold">
          Başlık
          <input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} className={`h-11 ${inputClass}`} />
        </label>
        <label className="grid gap-2 text-sm font-semibold">
          Yönerge
          <textarea rows={6} value={instructions} onChange={(e) => setInstructions(e.target.value)} className={`py-2 ${inputClass}`} />
        </label>
        <label className="grid gap-2 text-sm font-semibold">
          Son teslim (isteğe bağlı)
          <input type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} className={`h-11 max-w-[280px] ${inputClass}`} />
          <span className="text-[13px] font-normal text-muted">Tarayıcınızın saat dilimine göre kaydedilir. Boş bırakılırsa süre sınırı olmaz.</span>
        </label>

        <fieldset className="grid gap-3">
          <legend className="text-sm font-semibold">Rubrik</legend>
          <p className="text-[13px] text-muted">
            {RUBRIC_MIN_ROWS}–{RUBRIC_MAX_ROWS} kriter, her biri 1–{CRITERION_MAX_POINTS} puan. Rubrik ilk teslimden sonra değiştirilemez.
          </p>
          {rows.map((row, index) => (
            <div key={row.key} className="rounded-lg border border-border p-3">
              <div className="flex flex-wrap items-end gap-3">
                <label className="grid min-w-[240px] flex-1 gap-1 text-sm">
                  <span className="text-muted">Kriter {index + 1} açıklaması</span>
                  <input
                    value={row.description}
                    maxLength={500}
                    onChange={(e) => change(row.key, { description: e.target.value })}
                    className={`h-10 ${inputClass}`}
                  />
                </label>
                <label className="grid gap-1 text-sm">
                  <span className="text-muted">Azami puan</span>
                  <input
                    type="number"
                    min={1}
                    max={CRITERION_MAX_POINTS}
                    step={1}
                    value={row.max_points}
                    aria-label={`Kriter ${index + 1} azami puanı`}
                    onChange={(e) => change(row.key, { max_points: e.target.value })}
                    className={`h-10 w-24 ${inputClass}`}
                  />
                </label>
                <button
                  type="button"
                  className="h-10 text-sm font-semibold text-muted hover:underline disabled:opacity-40"
                  disabled={rows.length <= RUBRIC_MIN_ROWS}
                  onClick={() => setRows((all) => all.filter((r) => r.key !== row.key))}
                >
                  Kaldır
                </button>
              </div>
              {rowErrors[index] && (row.description !== "" || row.max_points !== "10") && (
                <p className="mt-2 text-[13px] text-accent">{rowErrors[index]}</p>
              )}
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-4">
            <button
              type="button"
              className={textLink}
              disabled={rows.length >= RUBRIC_MAX_ROWS}
              onClick={() => setRows((all) => [...all, newRow()])}
            >
              + Kriter ekle
            </button>
            <span className="ml-auto text-sm">
              Toplam: <span className="font-semibold">{Number.isFinite(total) ? total : "—"} puan</span>
            </span>
          </div>
        </fieldset>
      </div>

      {error && (
        <div className="mt-5">
          <Notice icon="alert">{error}</Notice>
        </div>
      )}
      <div className="mt-6 flex flex-wrap items-center gap-4">
        <button type="submit" className={primaryButton} disabled={!valid || busy}>
          {initial ? "Değişiklikleri kaydet" : "Taslak olarak oluştur"}
        </button>
        <button type="button" className="text-sm font-semibold text-muted hover:underline" onClick={onCancel}>
          Vazgeç
        </button>
      </div>
    </form>
  );
}
