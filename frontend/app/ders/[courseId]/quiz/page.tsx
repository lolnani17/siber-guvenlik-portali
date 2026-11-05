"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCourse } from "@/components/course-shell";
import { DemoNotice, primaryButton, textLink } from "@/components/shell";
import { Icon } from "@/components/icons";
import { demoQuiz } from "@/lib/mocks/demo";

/** S05: quiz question flow. Demo questions only; nothing is graded or stored. */
export default function QuizPage() {
  const course = useCourse();
  const router = useRouter();
  const [index, setIndex] = useState(0);
  const [choice, setChoice] = useState<string | null>(null);
  const question = demoQuiz[index]!;
  const total = demoQuiz.length;

  function submit() {
    if (!choice) return;
    if (index + 1 === total) router.push(`/ders/${course.id}/quiz/sonuc`);
    else {
      setIndex(index + 1);
      setChoice(null);
    }
  }

  return (
    <main className="mx-auto w-full max-w-[720px] px-6 py-8">
      <div className="mb-6">
        <DemoNotice />
      </div>
      <div className="flex text-sm font-semibold">
        <span className="text-ink-2">Örnek quiz</span>
        <span className="ml-auto">
          Soru {index + 1} / {total}
        </span>
      </div>
      <div className="mt-2 flex gap-1.5" aria-hidden>
        {demoQuiz.map((_, i) => (
          <span key={i} className={`h-1 flex-1 rounded ${i < index ? "bg-accent" : i === index ? "bg-ink-2" : "bg-border"}`} />
        ))}
      </div>

      <p className="mt-8 text-[13px] text-muted">Konu: {question.topic}</p>
      <h2 className="mt-1 font-serif text-[28px] leading-snug font-medium">{question.stem}</h2>

      <fieldset className="mt-8 space-y-3">
        <legend className="sr-only">Seçenekler</legend>
        {question.options.map((o) => {
          const selected = choice === o.key;
          return (
            <label
              key={o.key}
              className={`flex cursor-pointer items-center gap-4 rounded-[10px] border px-5 py-4 ${
                selected ? "border-2 border-accent bg-accent-soft" : "border-border bg-surface hover:border-border-strong"
              }`}
            >
              <input
                type="radio"
                name="answer"
                value={o.key}
                checked={selected}
                onChange={() => setChoice(o.key)}
                className="h-5 w-5 accent-accent"
              />
              <span className="w-4 font-semibold text-ink-2">{o.key}</span>
              <span className={o.code ? "font-mono text-[13px]" : "text-base"}>{o.text}</span>
            </label>
          );
        })}
      </fieldset>

      <div className="mt-8 flex items-center border-t border-border pt-6">
        <div>
          <Link href={`/ders/${course.id}`} className={textLink}>
            Ara ver
          </Link>
          <p className="text-[13px] text-muted">Kaldığın sorudan devam edersin.</p>
        </div>
        <button onClick={submit} disabled={!choice} className={`${primaryButton} ml-auto`}>
          Cevabı gönder
        </button>
      </div>
      <p className="mt-8 flex items-center gap-2 text-[13px] text-muted">
        <Icon name="info" size={16} />
        Gönderdiğin cevap değiştirilemez. Doğru cevaplar ve açıklamalar quiz bitince gösterilir.
      </p>
    </main>
  );
}
