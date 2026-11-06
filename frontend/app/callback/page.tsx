"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { userManager } from "@/lib/auth";

// The authorization code is single-use; React runs effects twice in development.
let pending: Promise<unknown> | null = null;

export default function Callback() {
  const router = useRouter();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    pending ??= userManager().signinRedirectCallback();
    pending
      .then(() => router.replace("/"))
      .catch(() => setFailed(true));
  }, [router]);

  return (
    <main className="grid flex-1 place-items-center text-sm text-muted">
      {failed ? (
        <Link className="underline" href="/">
          Giriş tamamlanamadı. Tekrar dene.
        </Link>
      ) : (
        "Giriş yapılıyor…"
      )}
    </main>
  );
}
