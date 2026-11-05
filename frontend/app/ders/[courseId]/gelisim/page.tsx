"use client";

import { useState } from "react";
import Link from "next/link";
import { useCourse } from "@/components/course-shell";
import { DemoNotice, textLink } from "@/components/shell";
import { Bar } from "@/components/bars";
import { topicAccuracy, weeklyScores } from "@/lib/mocks/demo";

const W = 760;
const H = 220;
const PAD = { left: 36, right: 24, top: 24, bottom: 32 };

/** Single-series line: one axis, recessive grid, last point labelled, table view for screen readers. */
function ScoreChart() {
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (i * plotW) / (weeklyScores.length - 1);
  const y = (v: number) => PAD.top + plotH - (plotH * v) / 10;
  const points = weeklyScores.map((s, i) => `${x(i)},${y(s.correct)}`).join(" ");
  const last = weeklyScores.at(-1)!;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Haftalık quiz puanı, 10 üzerinden">
      {[0, 5, 10].map((v) => (
        <g key={v}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} stroke={v === 0 ? "#c9ced6" : "#eef0f3"} />
          <text x={PAD.left - 10} y={y(v) + 4} textAnchor="end" fontSize="12" fill="#5b6474">
            {v}
          </text>
        </g>
      ))}
      <polyline points={points} fill="none" stroke="#8a1c3b" strokeWidth="2" />
      {weeklyScores.map((s, i) => (
        <g key={s.week}>
          <circle cx={x(i)} cy={y(s.correct)} r="4.5" fill="#8a1c3b" stroke="#f5f6f8" strokeWidth="2">
            <title>{`Hafta ${s.week}: ${s.correct} / 10`}</title>
          </circle>
          <text x={x(i)} y={H - 8} textAnchor="middle" fontSize="12" fill="#5b6474">
            Hafta {s.week}
          </text>
        </g>
      ))}
      <text x={x(weeklyScores.length - 1)} y={y(last.correct) - 14} textAnchor="middle" fontSize="13" fontWeight="600" fill="#101828">
        {last.correct} / 10
      </text>
    </svg>
  );
}

/** S07: the student's own progress (demo data until the quiz/analytics backend exists). */
export default function ProgressPage() {
  const course = useCourse();
  const [asTable, setAsTable] = useState(false);
  const weakest = topicAccuracy.toSorted((a, b) => a.correct / a.total - b.correct / b.total)[0]!;

  return (
    <main className="px-6 py-8 md:px-7">
      <div className="flex flex-wrap items-baseline gap-4">
        <h2 className="font-serif text-[38px] font-medium">Gelişimim</h2>
        <div className="ml-auto">
          <DemoNotice />
        </div>
      </div>
      <p className="mt-1 text-ink-2">Haftalık quiz sonuçlarından hesaplanır. Bu bilgileri yalnızca sen ve dersin hocası görür.</p>

      <div className="mt-8 grid gap-12 lg:grid-cols-[minmax(0,820px)_minmax(0,436px)]">
        <section>
          <div className="flex items-center">
            <h3 className="text-[15px] font-semibold">Haftalık quiz puanın</h3>
            <button onClick={() => setAsTable((v) => !v)} className={`${textLink} ml-auto`}>
              {asTable ? "Grafik olarak göster" : "Tablo olarak göster"}
            </button>
          </div>
          <div className="mt-4">
            {asTable ? (
              <table className="w-full text-left text-[15px]">
                <thead className="text-[13px] text-muted">
                  <tr>
                    <th className="py-2 font-semibold">Hafta</th>
                    <th className="py-2 font-semibold">Doğru</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border border-y border-border">
                  {weeklyScores.map((s) => (
                    <tr key={s.week}>
                      <td className="py-3">Hafta {s.week}</td>
                      <td className="py-3 font-medium">{s.correct} / 10</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <ScoreChart />
            )}
          </div>
        </section>

        <aside>
          <h3 className="text-[15px] font-semibold">Konulara göre doğru oranın</h3>
          <ul className="mt-5 space-y-5">
            {topicAccuracy.map((t, i) => (
              <li key={t.topic}>
                <div className="flex text-[15px]">
                  <span className="font-medium">{t.topic}</span>
                  <span className="ml-auto text-sm font-medium text-ink-2">
                    {t.correct} / {t.total} doğru
                  </span>
                </div>
                <div className="mt-2">
                  <Bar ratio={t.correct / t.total} emphasis={i >= topicAccuracy.length - 2} />
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-[13px] text-muted">Vurgulu konular, doğru oranı en düşük iki konudur.</p>
          <div className="mt-6 border-t border-border pt-5">
            <h3 className="text-[15px] font-semibold">Sıradaki adım</h3>
            <p className="mt-2 text-[15px] text-ink-2">{weakest.topic} konusunu Tutor’a anlattır, sonra alıştırma sorusu iste.</p>
            <Link
              href={`/ders/${course.id}/tutor?mod=explain_topic&q=${encodeURIComponent(weakest.topic)}`}
              className={`${textLink} mt-3 inline-block`}
            >
              Konuyu anlattır
            </Link>
          </div>
        </aside>
      </div>
    </main>
  );
}
