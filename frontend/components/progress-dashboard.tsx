"use client";

import { useEffect, useState } from "react";
import { Notice } from "@/components/shell";
import { useSession } from "@/lib/session";
import { describeError } from "@/lib/api";
import { studentProgress, teacherProgress, type ScoreHistoryItem, type StudentProgress, type TeacherProgress, type TeacherStudentProgress } from "@/lib/progress";

const percent = (value: number | null) => value === null ? "Veri yok" : `%${new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 }).format(value)}`;
const date = (value: string) => new Intl.DateTimeFormat("tr-TR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
const modeName = (mode: "practice" | "teacher") => mode === "practice" ? "Pratik" : "Resmî öğretmen quizi";

function Metric({ label, value, detail }: { label: string; value: string | number; detail?: string }) {
  return <article className="rounded-xl border border-border bg-surface p-4"><p className="text-sm text-muted">{label}</p><p className="mt-1 text-2xl font-semibold">{value}</p>{detail && <p className="mt-1 text-xs text-muted">{detail}</p>}</article>;
}

function ScoreChart({ items, label }: { items: ScoreHistoryItem[]; label: string }) {
  const scored = items.filter((item) => item.score_percent !== null);
  if (!scored.length) return <p className="text-sm text-muted">Grafik için tamamlanmış puanlı quiz verisi yok.</p>;
  const width = 640;
  const height = 190;
  const points = scored.map((item, index) => ({
    ...item,
    x: scored.length === 1 ? width / 2 : 24 + (index * (width - 48)) / (scored.length - 1),
    y: height - 20 - ((item.score_percent ?? 0) / 100) * (height - 45),
  }));
  return <div className="overflow-x-auto">
    <svg role="img" aria-label={label} viewBox={`0 0 ${width} ${height}`} className="min-w-[520px] w-full" preserveAspectRatio="none">
      {[0, 50, 100].map((tick) => <g key={tick}><line x1="24" x2={width - 24} y1={height - 20 - tick * (height - 45) / 100} y2={height - 20 - tick * (height - 45) / 100} stroke="currentColor" className="text-border" strokeDasharray="4 5"/><text x="0" y={height - 16 - tick * (height - 45) / 100} fontSize="12" fill="currentColor" className="text-muted">{tick}%</text></g>)}
      <polyline fill="none" stroke="currentColor" strokeWidth="3" className="text-accent" points={points.map((point) => `${point.x},${point.y}`).join(" ")} />
      {points.map((point, index) => <circle key={point.attempt_id} cx={point.x} cy={point.y} r="5" fill="currentColor" className="text-accent"><title>{`${index + 1}: ${percent(point.score_percent)} — ${point.quiz_title}`}</title></circle>)}
    </svg>
  </div>;
}

function Topics({ topics, title }: { topics: { topic: string; success_percent: number; questions_answered: number; correct_answers: number; incorrect_answers: number }[]; title: string }) {
  return <section className="rounded-xl border border-border bg-surface p-5" aria-label={title}>
    <h3 className="text-lg font-semibold">{title}</h3>
    {!topics.length ? <p className="mt-3 text-sm text-muted">Konu verisi henüz yok.</p> : <ul className="mt-4 space-y-4">{topics.map((topic) => <li key={topic.topic}>
      <div className="flex flex-wrap justify-between gap-2 text-sm"><span className="font-medium">{topic.topic}</span><span>{percent(topic.success_percent)} · {topic.correct_answers}/{topic.questions_answered} doğru</span></div>
      <div className="mt-2 h-2 rounded bg-soft" role="progressbar" aria-label={`${topic.topic} başarı oranı`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={topic.success_percent}><div className="h-2 rounded bg-accent" style={{ width: `${Math.max(0, Math.min(100, topic.success_percent))}%` }} /></div>
      <p className="mt-1 text-xs text-muted">{topic.questions_answered} yanıt örneği</p>
    </li>)}</ul>}
  </section>;
}

export function StudentProgressDashboard({ courseId }: { courseId: string }) {
  const { token, handleAuthError } = useSession();
  const [data, setData] = useState<StudentProgress | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    studentProgress(token(), courseId, 30, offset).then((result) => {
      if (active) { setData(result); setError(null); }
    }).catch((e) => {
      if (active) { handleAuthError(e); setError(describeError(e)); }
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token, courseId, offset, handleAuthError]);

  if (loading && !data) return <main className="p-6" role="status">İlerleme verileri yükleniyor…</main>;
  if (error && !data) return <main className="p-6"><Notice icon="alert">{error}</Notice></main>;
  if (!data) return null;
  const history = data.chronological_score_history;
  return <main className="space-y-6 px-6 py-7 md:px-7">
    <div><h2 className="font-serif text-3xl">İlerleme</h2><p className="mt-1 text-sm text-muted">Bu ders için yalnızca kendi tamamlanmış quiz sonuçların.</p></div>
    {error && <Notice icon="alert">{error}</Notice>}
    <Notice>Pratik sonuçlar öğrenme amaçlıdır; resmî ders notu değildir. Bu görünüm mastery/tam öğrenme tahmini yapmaz.</Notice>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Genel ilerleme">
      <Metric label="Tamamlanan quiz denemesi" value={data.completed_attempts} detail={`${data.distinct_completed_quizzes} farklı quiz`} />
      <Metric label="Doğru yanıt" value={data.correct_answers} />
      <Metric label="Yanlış yanıt" value={data.incorrect_answers} />
      <Metric label="Yanıtlanan soru" value={data.total_questions_answered} />
    </section>
    <section className="rounded-xl border border-border bg-surface p-5"><div className="mb-3"><h3 className="text-lg font-semibold">Quiz puan geçmişi</h3><p className="text-sm text-muted">Gösterilen sayfa, backend’in kronolojik geçmiş sırasını izler.</p></div><ScoreChart items={history.items} label="Tamamlanan quizlerin kronolojik puan grafiği" />
      <div className="mt-3 flex items-center justify-between text-sm"><span>{history.total} tamamlanmış deneme · Sayfa {Math.floor(history.offset / history.limit) + 1}</span><div className="flex gap-2"><button className="rounded border border-border px-3 py-1 disabled:opacity-40" disabled={history.offset <= 0 || loading} onClick={() => { setLoading(true); setOffset(Math.max(0, history.offset - history.limit)); }}>Önceki</button><button className="rounded border border-border px-3 py-1 disabled:opacity-40" disabled={history.offset + history.limit >= history.total || loading} onClick={() => { setLoading(true); setOffset(history.offset + history.limit); }}>Sonraki</button></div></div>
    </section>
    <section className="grid gap-4 md:grid-cols-2"><Metric label="Pratik ortalaması" value={percent(data.practice_quiz_statistics.average_score_percent)} detail={`${data.practice_quiz_statistics.completed_attempts} tamamlandı · ${data.practice_quiz_statistics.distinct_completed_quizzes} farklı quiz · ${data.practice_quiz_statistics.scored_attempts} puanlı`} /><Metric label="Resmî quiz ortalaması" value={percent(data.official_quiz_statistics.average_score_percent)} detail={`${data.official_quiz_statistics.completed_attempts} tamamlandı · ${data.official_quiz_statistics.distinct_completed_quizzes} farklı quiz · ${data.official_quiz_statistics.scored_attempts} puanlı; ders notu değildir`} /></section>
    <Topics topics={data.topic_performance} title="Konu performansı" />
    <section className="rounded-xl border border-border bg-surface p-5"><h3 className="text-lg font-semibold">Son quiz etkinliği</h3>{!data.recent_activity.length ? <p className="mt-3 text-sm text-muted">Henüz tamamlanmış quiz yok.</p> : <ul className="mt-3 divide-y divide-border">{data.recent_activity.map((item) => <li key={item.attempt_id} className="flex flex-wrap justify-between gap-2 py-3 text-sm"><span><span className="font-medium">{item.quiz_title}</span><span className="ml-2 text-muted">{modeName(item.mode)} · {date(item.submitted_at)}</span></span><span>{item.score_percent === null ? "Puan yok" : `${percent(item.score_percent)} (${item.score_points}/${item.max_points})`}</span></li>)}</ul>}</section>
    {data.repeated_attempt_information.length > 0 && <section className="rounded-xl border border-border bg-surface p-5"><h3 className="text-lg font-semibold">Tekrar çözülen quizler</h3><ul className="mt-3 space-y-2 text-sm">{data.repeated_attempt_information.map((item) => <li key={`${item.quiz_id}-${item.mode}`} className="flex justify-between gap-3"><span>{item.quiz_title} · {modeName(item.mode)} ({item.completed_attempts} deneme)</span><span>{percent(item.latest_score_percent)}</span></li>)}</ul></section>}
  </main>;
}

function ModeMetrics({ title, stats }: { title: string; stats: TeacherStudentProgress["practice_quiz_statistics"] }) {
  return <div className="text-xs">{title ? `${title}: ` : ""}{stats.completed_attempts} deneme · ort. {percent(stats.average_score_percent)} · {stats.correct_answers} doğru / {stats.incorrect_answers} yanlış</div>;
}

export function TeacherProgressDashboard({ courseId }: { courseId: string }) {
  const { token, handleAuthError } = useSession();
  const [data, setData] = useState<TeacherProgress | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    teacherProgress(token(), courseId, 20, offset).then((result) => {
      if (active) { setData(result); setError(null); }
    }).catch((e) => {
      if (active) { handleAuthError(e); setError(describeError(e)); }
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token, courseId, offset, handleAuthError]);
  if (loading && !data) return <main className="p-6" role="status">Ders ilerlemesi yükleniyor…</main>;
  if (error && !data) return <main className="p-6"><Notice icon="alert">{error}</Notice></main>;
  if (!data) return null;
  const practice = data.class_performance.practice;
  const official = data.class_performance.official;
  const topics = [...data.practice_topic_performance.map((item) => ({ ...item, modeLabel: "Pratik" })), ...data.official_topic_performance.map((item) => ({ ...item, modeLabel: "Resmî" }))].sort((a, b) => a.success_percent - b.success_percent).slice(0, 5);
  const roster = data.students;
  return <main className="space-y-6 px-6 py-7 md:px-7">
    <div><h2 className="font-serif text-3xl">Ders ilerlemesi</h2><p className="mt-1 text-sm text-muted">Yalnızca bu derse kayıtlı öğrencilerin tamamlanmış quiz etkinliği.</p></div>
    {error && <Notice icon="alert">{error}</Notice>}
    <Notice>Bu özet ders notu veya mastery tahmini değildir. Pratik sonuçlar resmî değerlendirmelerden ayrı gösterilir.</Notice>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Sınıf özeti">
      <Metric label="Kayıtlı öğrenci" value={data.enrolled_student_count} />
      <Metric label="Quiz tamamlayan öğrenci" value={data.students_with_completed_quizzes} />
      <Metric label="Pratik sınıf ortalaması" value={percent(practice.average_student_score_percent)} detail={`${practice.students_with_scores} öğrenci örneği · ${practice.completed_attempts} deneme · ${practice.correct_answers} doğru / ${practice.incorrect_answers} yanlış`} />
      <Metric label="Resmî quiz sınıf ortalaması" value={percent(official.average_student_score_percent)} detail={`${official.students_with_scores} öğrenci örneği · ${official.completed_attempts} deneme · ${official.correct_answers} doğru / ${official.incorrect_answers} yanlış`} />
    </section>
    <section className="rounded-xl border border-border bg-surface p-5"><h3 className="text-lg font-semibold">Sınıfta gelişime açık konular</h3><p className="text-sm text-muted">Tamamlanmış yanıtlardaki başarı oranına göre; az örnek kesin sonuç göstermez.</p>{topics.length ? <ul className="mt-4 grid gap-3 md:grid-cols-2">{topics.map((topic) => <li key={`${topic.modeLabel}-${topic.topic}`} className="rounded-lg bg-soft p-3"><div className="flex justify-between gap-2 text-sm font-medium"><span>{topic.topic}</span><span>{percent(topic.success_percent)}</span></div><p className="mt-1 text-xs text-muted">{topic.modeLabel} · {topic.answered_question_samples} yanıt · {topic.student_samples} öğrenci · {topic.correct_answers} doğru / {topic.incorrect_answers} yanlış</p></li>)}</ul> : <p className="mt-3 text-sm text-muted">Konu verisi henüz yok.</p>}</section>
    <section className="rounded-xl border border-border bg-surface p-5"><h3 className="text-lg font-semibold">Öğrenci ilerlemesi</h3><p className="mt-1 text-sm text-muted">Sayfalama yalnız öğrenci listesini etkiler; sınıf özetleri tüm kayıtlı öğrencileri kapsar.</p>
      {loading && <p className="mt-3 text-sm text-muted" role="status">Öğrenciler yükleniyor…</p>}
      {!roster.total ? <p className="mt-3 text-sm text-muted">Bu derse henüz öğrenci kaydı yok.</p> : <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[650px] text-left text-sm"><thead className="border-b border-border text-muted"><tr><th className="py-2 pr-3">Öğrenci</th><th className="py-2 pr-3">Tamamlanan</th><th className="py-2 pr-3">Pratik</th><th className="py-2 pr-3">Resmî</th><th className="py-2">Son quizler</th></tr></thead><tbody className="divide-y divide-border">{roster.items.map((student) => <tr key={student.student_id}><th scope="row" className="py-3 pr-3 font-medium">{student.display_name}</th><td className="py-3 pr-3">{student.completed_attempts} ({student.distinct_completed_quizzes} farklı quiz)</td><td className="py-3 pr-3"><ModeMetrics title="" stats={student.practice_quiz_statistics} /></td><td className="py-3 pr-3"><ModeMetrics title="" stats={student.official_quiz_statistics} /></td><td className="py-3">{student.chronological_score_history.length ? student.chronological_score_history.map((item) => `${item.quiz_title}: ${percent(item.score_percent)}`).join(" · ") : "Henüz quiz yok"}</td></tr>)}</tbody></table></div>}
      <div className="mt-4 flex items-center justify-between text-sm"><span>{roster.total} kayıtlı öğrenci · Sayfa {Math.floor(roster.offset / roster.limit) + 1}</span><div className="flex gap-2"><button aria-label="Önceki öğrenci sayfası" className="rounded border border-border px-3 py-1 disabled:opacity-40" disabled={roster.offset <= 0 || loading} onClick={() => { setLoading(true); setOffset(Math.max(0, roster.offset - roster.limit)); }}>Önceki</button><button aria-label="Sonraki öğrenci sayfası" className="rounded border border-border px-3 py-1 disabled:opacity-40" disabled={roster.offset + roster.limit >= roster.total || loading} onClick={() => { setLoading(true); setOffset(roster.offset + roster.limit); }}>Sonraki</button></div></div>
    </section>
    <p className="text-xs text-muted">Sınıf ortalamaları, puanlı sonucu olan öğrencilerin backend tarafından eşit ağırlıklandırılmış ortalamasıdır.</p>
  </main>;
}
