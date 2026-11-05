"use client";

import { DemoNotice } from "@/components/shell";
import { Bar } from "@/components/bars";
import { classSummary as s } from "@/lib/mocks/demo";

/** H01: class summary. Demo data until analytics endpoints (GET /analytics/class/{id}) exist. */
export default function ClassSummary() {
  return (
    <main className="px-6 py-8 md:px-7">
      <div className="flex flex-wrap items-baseline gap-4">
        <h2 className="font-serif text-[38px] font-medium">Ders özeti</h2>
        <div className="ml-auto">
          <DemoNotice />
        </div>
      </div>
      <p className="mt-1 text-ink-2">{s.week}. Yalnızca bu derse kayıtlı öğrencilerin verisi.</p>

      <dl className="mt-8 grid grid-cols-2 gap-y-6 border-b border-border pb-8 lg:grid-cols-4">
        {s.stats.map((stat, i) => (
          <div key={stat.label} className={i > 0 ? "lg:border-l lg:border-border lg:pl-6" : ""}>
            <dd className="font-serif text-[40px] leading-tight font-medium">{stat.value}</dd>
            <dt className="mt-2 text-sm text-ink-2">{stat.label}</dt>
          </div>
        ))}
      </dl>

      <div className="mt-8 grid gap-12 lg:grid-cols-[minmax(0,760px)_minmax(0,436px)]">
        <div>
          <section>
            <h3 className="text-[15px] font-semibold">Konulara göre sınıfın doğru oranı</h3>
            <ul className="mt-5 space-y-4">
              {s.topics.map((t, i) => (
                <li key={t.topic} className="grid grid-cols-[180px_1fr_56px] items-center gap-4">
                  <span className="font-medium">{t.topic}</span>
                  <Bar ratio={t.percent / 100} emphasis={i < 2} />
                  <span className="text-right text-sm font-semibold">%{t.percent}</span>
                </li>
              ))}
            </ul>
          </section>

          <section className="mt-10">
            <h3 className="text-[15px] font-semibold">Kaynaklarda cevabı bulunamayan sorular</h3>
            <p className="text-[13px] text-muted">Müfredatta eksik kalan konuları gösterir. Öğrenci adları gösterilmez.</p>
            <ul className="mt-3 divide-y divide-border border-y border-border">
              {s.notFound.map((q) => (
                <li key={q.question} className="flex py-3 text-[15px]">
                  <span className="font-medium">{q.question}</span>
                  <span className="ml-auto text-sm text-ink-2">{q.students} öğrenci sordu</span>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside>
          <h3 className="text-[15px] font-semibold">Destek gerekebilecek öğrenciler</h3>
          <p className="text-[13px] text-muted">Düşük quiz puanı ve düşük etkileşim birlikte görüldüğünde listelenir.</p>
          <ul className="mt-3 divide-y divide-border border-y border-border">
            {s.needsSupport.map((st) => (
              <li key={st.name} className="py-3">
                <p className="font-semibold">{st.name}</p>
                <p className="text-[13px] text-ink-2">{st.reason}</p>
              </li>
            ))}
          </ul>
          <h3 className="mt-10 text-[15px] font-semibold">Bu hafta en çok sorulan konular</h3>
          <ul className="mt-3 space-y-2">
            {s.popular.map((p) => (
              <li key={p.topic} className="flex text-[15px]">
                {p.topic}
                <span className="ml-auto text-sm font-medium text-ink-2">{p.count} soru</span>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </main>
  );
}
