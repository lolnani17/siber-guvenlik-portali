"use client";

import Link from "next/link";
import { useCourse } from "@/components/course-shell";
import { DemoNotice, primaryButton, textLink } from "@/components/shell";
import { Bar } from "@/components/bars";
import { useSession } from "@/lib/session";
import { topicAccuracy, weeklyScores } from "@/lib/mocks/demo";

/** S03: course home. The quiz and score blocks are demo data until the quiz backend exists. */
export default function CourseHome() {
  const course = useCourse();
  const { profile } = useSession();
  const root = `/ders/${course.id}`;
  const firstName = profile?.display_name.split(" ")[0];
  const recent = weeklyScores.slice(-4);
  const latest = recent.at(-1)!;
  const weakest = topicAccuracy.toSorted((a, b) => a.correct / a.total - b.correct / b.total).slice(0, 2);

  return (
    <main className="px-6 py-8 md:px-7">
      <div className="flex flex-wrap items-baseline gap-4">
        <h2 className="font-serif text-[38px] font-medium">{firstName ? `Merhaba, ${firstName}` : "Merhaba"}</h2>
        <div className="ml-auto">
          <DemoNotice />
        </div>
      </div>

      <div className="mt-6 grid gap-12 lg:grid-cols-[minmax(0,820px)_minmax(0,436px)]">
        <div>
          <section className="rounded-xl border border-border bg-surface p-7">
            <p className="text-[13px] font-semibold text-accent">Hafta 6 quizi</p>
            <h3 className="mt-1 font-serif text-[28px] font-medium">10 soru, yaklaşık 15 dakika</h3>
            <div className="mt-2 flex flex-wrap items-end gap-4">
              <p className="max-w-[520px] text-[15px] text-ink-2">
                Ara verirsen kaldığın sorudan devam edersin.
              </p>
              <Link href={`${root}/quiz`} className={`${primaryButton} ml-auto`}>
                Quize başla
              </Link>
            </div>
          </section>

          <section className="mt-10">
            <h3 className="text-[13px] font-semibold text-muted">Kaldığın yerden</h3>
            <ul className="mt-2 divide-y divide-border border-y border-border">
              <li className="flex items-center py-4">
                <span>
                  <span className="block font-medium">AI Tutor</span>
                  <span className="text-[13px] text-muted">Önceki sohbetlerin sol panelde saklanır.</span>
                </span>
                <Link href={`${root}/tutor`} className={`${textLink} ml-auto`}>
                  Sohbete dön
                </Link>
              </li>
            </ul>
          </section>

          <section className="mt-10">
            <h3 className="text-[13px] font-semibold text-muted">Üzerinde durman önerilen konular</h3>
            <ul className="mt-2 divide-y divide-border border-y border-border">
              {weakest.map((t) => (
                <li key={t.topic} className="flex flex-wrap items-center gap-x-8 gap-y-1 py-4">
                  <span>
                    <span className="block font-medium">{t.topic}</span>
                    <span className="text-[13px] text-muted">
                      Tüm quizlerde {t.correct} / {t.total} doğru
                    </span>
                  </span>
                  <Link
                    href={`${root}/tutor?mod=explain_topic&q=${encodeURIComponent(t.topic)}`}
                    className={`${textLink} ml-auto`}
                  >
                    Konuyu anlattır
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside>
          <h3 className="text-[13px] font-semibold text-muted">Quiz puanların</h3>
          <p className="mt-1 font-serif text-[56px] leading-tight font-medium">{latest.correct} / 10</p>
          <p className="text-sm text-ink-2">Hafta {latest.week} sonucu.</p>
          <ul className="mt-6 space-y-3">
            {recent.map((w, i) => (
              <li key={w.week} className="grid grid-cols-[72px_1fr_56px] items-center gap-3 text-sm">
                <span className="text-ink-2">Hafta {w.week}</span>
                <Bar ratio={w.correct / 10} emphasis={i === recent.length - 1} />
                <span className="text-right font-medium">{w.correct} / 10</span>
              </li>
            ))}
          </ul>
          <Link href={`${root}/gelisim`} className={`${textLink} mt-6 inline-block`}>
            Gelişimimi gör
          </Link>
        </aside>
      </div>
    </main>
  );
}
