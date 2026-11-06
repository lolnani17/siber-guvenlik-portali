"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useSession } from "@/lib/session";
import { homePathFor } from "@/lib/courses";
import { Icon } from "@/components/icons";

function initials(name: string | undefined): string {
  if (!name) return "";
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toLocaleUpperCase("tr-TR"))
    .join("");
}

/** Signed-in frame: dark rail (top bar on small screens) plus the page. Redirects signed-out visitors to /. */
export function AppFrame({ children }: { children: React.ReactNode }) {
  const { user, profile, signOut } = useSession();
  const router = useRouter();

  useEffect(() => {
    if (user === null) router.replace("/");
  }, [user, router]);

  if (!user) return null;
  const home = homePathFor(profile?.roles ?? []);

  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <nav
        aria-label="Genel menü"
        className="flex items-center gap-4 bg-stage px-4 py-2 text-white md:sticky md:top-0 md:h-dvh md:w-[76px] md:flex-col md:px-2 md:py-5"
      >
        <Link href={home} className="font-serif text-xl font-semibold">
          SGP
        </Link>
        <Link
          href={home}
          className="flex items-center gap-2 rounded-lg bg-white/10 px-3 py-1.5 text-xs font-semibold md:mt-6 md:w-full md:flex-col md:gap-1 md:py-2.5"
        >
          <Icon name="book" size={22} />
          Dersler
        </Link>
        <button
          onClick={signOut}
          title="Çıkış yap"
          className="ml-auto flex items-center gap-2 text-xs text-white/80 hover:text-white md:mt-auto md:ml-0 md:flex-col"
        >
          <span className="grid h-9 w-9 place-items-center rounded-full bg-white/15 text-sm font-semibold text-white">
            {initials(profile?.display_name ?? user.profile.preferred_username)}
          </span>
          Çıkış
        </button>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">{children}</div>
    </div>
  );
}

export type Tab = { href: string; label: string; exact?: boolean };

export function PageHeader({
  eyebrow,
  title,
  aside,
  tabs,
}: {
  eyebrow: string;
  title: string;
  aside?: React.ReactNode;
  tabs?: Tab[];
}) {
  const pathname = usePathname();
  return (
    <header className="border-b border-border bg-surface px-6 pt-5 md:px-7">
      <div className="flex items-start gap-4">
        <div className={tabs ? "" : "pb-6"}>
          <p className="text-[13px] text-ink-2">{eyebrow}</p>
          <h1 className="font-serif text-3xl font-medium">{title}</h1>
        </div>
        {aside && <div className="ml-auto text-right">{aside}</div>}
      </div>
      {tabs && (
        <nav aria-label="Ders sekmeleri" className="mt-3 flex gap-7 overflow-x-auto">
          {tabs.map((tab) => {
            const active = tab.exact ? pathname === tab.href : pathname.startsWith(tab.href);
            return (
              <Link
                key={tab.href}
                href={tab.href}
                aria-current={active ? "page" : undefined}
                className={`border-b-[3px] pb-2 text-[15px] whitespace-nowrap ${
                  active ? "border-accent font-semibold text-foreground" : "border-transparent font-medium text-muted hover:text-foreground"
                }`}
              >
                {tab.label}
              </Link>
            );
          })}
        </nav>
      )}
    </header>
  );
}

/** Marks screens whose data is not backed by an API yet (handover: mock data must be visible as such). */
/** Marks a screen whose data comes from lib/mocks/demo.ts, never from the API. */
export function DemoNotice() {
  return (
    <p className="flex items-center gap-2 text-[13px] text-muted">
      <Icon name="info" size={16} />
      Örnek veri: henüz backend’e bağlı değil
    </p>
  );
}

export function Notice({ children, icon = "info" }: { children: React.ReactNode; icon?: "info" | "alert" | "wifiOff" }) {
  return (
    <div role="status" className="flex gap-3 rounded-[10px] bg-soft px-4 py-3 text-sm text-ink-2">
      <Icon name={icon} size={18} className="mt-0.5 shrink-0" />
      <div>{children}</div>
    </div>
  );
}

export const primaryButton =
  "inline-flex h-11 items-center justify-center rounded-lg bg-accent px-5 text-[15px] font-semibold text-white hover:bg-accent/90 disabled:opacity-40";
export const textLink = "text-sm font-semibold text-accent hover:underline";
