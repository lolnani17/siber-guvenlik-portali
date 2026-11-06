"use client";

import Link from "next/link";
import { useCourse } from "@/components/course-shell";
import { DemoNotice, primaryButton, textLink } from "@/components/shell";
import { Bar } from "@/components/bars";
import { demoResult } from "@/lib/mocks/demo";

/** S06: quiz result with per-topic breakdown and explanations of wrong answers (demo data). */
export default function QuizResultPage() {
  const course = useCourse();
  const root = `/ders/${course.id}`;
  const r = demoResult;

  return (
    <main className="mx-auto w-full max-w-[720px] px-6 py-8">
      <div className="mb-6">
        <DemoNotice />
      </div>
      <p className="text-sm font-semibold text-ink-2">Hafta {r.week} quizi tamamlandı</p>
      <div className="flex flex-wrap items-end gap-4">
        <p className="font-serif text-[64px] leading-tight font-medium">
          {r.correct} / {r.total}
        </p>
        <Link href={`${root}/gelisim`} className={`${primaryButton} mb-3 ml-auto`}>
          Gelişimimi gör
        </Link>
      </div>
      <p className="text-[15px] text-ink-2">Sonucun kaydedildi; bu quiz yeniden puanlanmaz.</p>

      <h3 className="mt-10 text-[13px] font-semibold text-muted">Konulara göre</h3>
      <ul className="mt-3 space-y-3">
        {r.byTopic.map((t) => (
          <li key={t.topic} className="grid grid-cols-[160px_1fr_88px] items-center gap-4">
            <span className="font-medium">{t.topic}</span>
            <Bar ratio={t.correct / t.total} emphasis={t.correct === t.total} />
            <span className="text-right text-sm font-medium">
              {t.correct} / {t.total} doğru
            </span>
          </li>
        ))}
      </ul>

      <h3 className="mt-10 text-[13px] font-semibold text-muted">Yanlış cevapların</h3>
      <ul className="mt-2 divide-y divide-border border-y border-border">
        {r.mistakes.map((m) => (
          <li key={m.label} className="py-4">
            <p className="text-[13px] text-muted">{m.label}</p>
            <p className="font-semibold">{m.stem}</p>
            <p className="mt-1 text-sm font-medium text-ink-2">{m.answer}</p>
            <p className="mt-2 font-serif text-base leading-relaxed">{m.explanation}</p>
            <Link
              href={`${root}/tutor?mod=explain_topic&q=${encodeURIComponent(m.stem)}`}
              className={`${textLink} mt-3 inline-block`}
            >
              Tutor’a anlattır
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
