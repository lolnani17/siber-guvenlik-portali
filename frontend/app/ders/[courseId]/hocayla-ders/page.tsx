"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useCourse } from "@/components/course-shell";
import { Notice, primaryButton } from "@/components/shell";
import { Icon } from "@/components/icons";

/**
 * S08a: "Hocayla ders" start screen. Voice and the professor's likeness need written consent and
 * a TTS/avatar renderer (contract §7), so for now the lesson opens as a written
 * "Konu anlat" (explain_topic) conversation in the tutor.
 */
export default function TwinStart() {
  const course = useCourse();
  const router = useRouter();
  const [topic, setTopic] = useState("");

  function start() {
    const q = topic.trim();
    if (!q) return;
    router.push(`/ders/${course.id}/tutor?mod=explain_topic&q=${encodeURIComponent(q)}`);
  }

  return (
    <main className="mx-auto grid w-full max-w-[1000px] gap-10 px-6 py-10 md:grid-cols-[300px_1fr]">
      <figure className="relative flex aspect-[3/4] flex-col justify-between overflow-hidden rounded-[14px] bg-stage p-5 text-white">
        <figcaption>
          <p className="font-semibold">Dersin hocası</p>
          <p className="text-xs text-[#b8bfcc]">Yapay zeka ikizi</p>
        </figcaption>
        <svg viewBox="0 0 200 220" className="mx-auto w-2/3 text-[#2e3646]" aria-hidden>
          <ellipse cx="100" cy="70" rx="40" ry="46" fill="currentColor" />
          <path d="M20 220c4-60 40-84 80-84s76 24 80 84z" fill="currentColor" />
        </svg>
        <p className="rounded-lg bg-black/40 px-3 py-2 text-[13px] text-[#d5dae3]">
          Sesli anlatım ve görüntü, hocanın yazılı izni ve ses altyapısı hazır olunca açılacak.
        </p>
      </figure>

      <div>
        <h2 className="font-serif text-[40px] leading-tight font-medium">Bugün ne öğrenmek istersin?</h2>
        <p className="mt-3 max-w-[560px] text-[17px] leading-relaxed text-ink-2">
          Bir konu yaz; {course.code} kaynaklarından adım adım anlatılsın. Anlatım şimdilik AI Tutor’da
          yazılı olarak açılır, aklına takılanı aynı sohbette sorabilirsin.
        </p>
        <form
          className="mt-8 rounded-xl border border-border-strong bg-surface p-5 focus-within:border-accent"
          onSubmit={(e) => {
            e.preventDefault();
            start();
          }}
        >
          <label htmlFor="konu" className="sr-only">
            Konu
          </label>
          <textarea
            id="konu"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            rows={2}
            maxLength={4000}
            placeholder="Örneğin: SQL injection nedir, parametreli sorgu bunu nasıl önler?"
            className="w-full resize-none bg-transparent text-lg outline-none placeholder:text-muted"
          />
          <div className="mt-3 flex items-center gap-4">
            <p className="text-[13px] text-muted">Konu, kavram ya da ders notundaki bir başlık yazabilirsin.</p>
            <button type="submit" disabled={!topic.trim()} className={`${primaryButton} ml-auto`}>
              Anlatıma başla
            </button>
          </div>
        </form>
        <div className="mt-8">
          <Notice>
            Anlatım ve cevaplar yapay zeka tarafından üretilir, dersin hocasının onayından geçmemiştir.
          </Notice>
        </div>
        <p className="mt-4 flex items-center gap-2 text-[13px] text-muted">
          <Icon name="book" size={16} /> Yalnızca bu dersin kaynakları kullanılır.
        </p>
      </div>
    </main>
  );
}
