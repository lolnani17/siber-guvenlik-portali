"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useSession } from "@/lib/session";
import { homePathFor } from "@/lib/courses";
import { Icon } from "@/components/icons";
import { primaryButton } from "@/components/shell";

/** S01: sign-in landing. Signed-in users go straight to their role's home. */
export default function Landing() {
  const { user, profile, signIn } = useSession();
  const router = useRouter();

  useEffect(() => {
    if (user && profile) router.replace(homePathFor(profile.roles));
  }, [user, profile, router]);

  if (user !== null) return null;

  return (
    <main className="grid min-h-dvh md:grid-cols-2">
      <section className="flex flex-col bg-stage px-8 py-10 text-white md:px-[72px] md:py-14">
        <p className="font-serif text-[22px] font-semibold">SGP</p>
        <div className="my-auto py-12">
          <h1 className="max-w-[560px] font-serif text-[44px] leading-[1.1] font-medium md:text-[52px]">
            Siber Güvenlik Öğrenme Portalı
          </h1>
          <p className="mt-6 max-w-[520px] text-lg leading-relaxed text-[#c9ced6]">
            Ders notlarına dayanan yapay zeka asistanı: soru sor, konu anlattır, alıştırma yap.
            Cevaplar dayandığı ders kaynağını ve sayfasını gösterir.
          </p>
          <figure className="mt-12 max-w-[560px] rounded-xl bg-[#1f2636] p-6">
            <figcaption className="mb-4 inline-flex items-center gap-2 rounded-md border border-[#3a4357] px-2.5 py-1 text-xs font-semibold text-[#c9ced6]">
              <Icon name="info" size={14} />
              Örnek görünüm: gerçek bir AI cevabı ya da kaynak değil
            </figcaption>
            <p className="text-sm font-semibold text-[#b8bfcc]">Parametreli sorgu neden güvenli?</p>
            <p className="mt-2 font-serif text-lg leading-relaxed">
              Sorgunun kalıbı ve kullanıcının girdiği değer veritabanına ayrı gönderilir; değer hiçbir
              zaman komut olarak çalışmaz. <span className="text-[#e07a96]">[1]</span>
            </p>
            <p className="mt-4 inline-flex items-center gap-2 rounded-md bg-[#2a3244] px-3 py-1.5 text-[13px] text-[#d5dae3]">
              <Icon name="file" size={16} className="text-[#e07a96]" />
              [1] Ders notu, s. 47
            </p>
          </figure>
        </div>
        <p className="text-sm text-[#8a93a3]">Pilot sürüm: bu dönem 10’dan az öğrenciyle deneniyor.</p>
      </section>
      <section className="flex items-center justify-center bg-surface px-8 py-16">
        <div className="w-full max-w-[440px]">
          <h2 className="font-serif text-[40px] font-medium">Giriş yap</h2>
          <p className="mt-3 text-base leading-relaxed text-ink-2">
            Üniversite hesabınla giriş yaparsın. Şifren bu portalda saklanmaz.
          </p>
          <button onClick={signIn} className={`${primaryButton} mt-8 w-full`}>
            Üniversite hesabıyla giriş yap
          </button>
          <p className="mt-6 text-sm text-muted">Giriş yapamıyorsan dersin asistanına başvur.</p>
        </div>
      </section>
    </main>
  );
}
