"use client";

import { useEffect, useRef, useState } from "react";
import { MAX_RECORDING_MS, speech, transcribe } from "@/lib/voice";

/** Plays one stored answer through the server's text-to-speech; click again to stop. */
export function ListenButton({
  messageId,
  token,
  voiceLabel,
  autoPlay = false,
}: {
  messageId: string;
  token: () => string;
  voiceLabel: string;
  /** Voice conversation mode: read the answer aloud as soon as it arrives. */
  autoPlay?: boolean;
}) {
  const [state, setState] = useState<"idle" | "loading" | "playing" | "error">("idle");
  const player = useRef<HTMLAudioElement>(null);
  const objectUrl = useRef<string | null>(null);

  // The <audio> element stops with the component; only the blob URL needs releasing.
  useEffect(() => () => void (objectUrl.current && URL.revokeObjectURL(objectUrl.current)), []);

  const toggle = async () => {
    const element = player.current;
    if (!element || state === "loading") return;
    if (state === "playing") {
      element.pause();
      setState("idle");
      return;
    }
    try {
      if (!objectUrl.current) {
        setState("loading");
        objectUrl.current = URL.createObjectURL(await speech(token(), messageId));
        element.src = objectUrl.current;
      }
      element.currentTime = 0;
      await element.play();
      setState("playing");
    } catch {
      setState("error");
    }
  };

  const toggleRef = useRef(toggle);
  useEffect(() => {
    toggleRef.current = toggle;
  });
  useEffect(() => {
    if (!autoPlay) return;
    // Deferred so the <audio> element is mounted; the student's mic click earlier counts as
    // the user gesture browsers require for playback with sound.
    const id = setTimeout(() => void toggleRef.current(), 0);
    return () => clearTimeout(id);
  }, [autoPlay]);

  return (
    <div className="mt-2 flex items-center gap-2 text-xs text-muted">
      <button
        type="button"
        onClick={toggle}
        aria-pressed={state === "playing"}
        className="rounded-full border border-border px-3 py-1 font-medium text-foreground hover:border-accent"
      >
        {state === "loading" ? "Hazırlanıyor…" : state === "playing" ? "■ Durdur" : "▶ Dinle"}
      </button>
      <span>{state === "error" ? "Ses şu an oluşturulamadı." : voiceLabel}</span>
      <audio ref={player} onEnded={() => setState("idle")} hidden />
    </div>
  );
}

/**
 * Records a spoken question and hands back its transcript, which goes into the message box so
 * the student can check it before sending. Recording stops on a second click or after 60 s.
 */
export function MicButton({
  token,
  disabled,
  onText,
  onError,
}: {
  token: () => string;
  disabled: boolean;
  onText: (text: string) => void;
  onError: (message: string) => void;
}) {
  const [state, setState] = useState<"idle" | "asking" | "recording" | "transcribing">("idle");
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      recorder.current?.stream.getTracks().forEach((t) => t.stop());
    },
    [],
  );

  const start = async () => {
    let stream: MediaStream;
    setState("asking"); // the browser's permission prompt may stay open for a while
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setState("idle");
      onError("Mikrofona erişilemedi. Tarayıcıda mikrofon izni ver.");
      return;
    }
    const chunks: Blob[] = [];
    const rec = new MediaRecorder(stream);
    recorder.current = rec;
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      if (timer.current) clearTimeout(timer.current);
      setState("transcribing");
      try {
        const text = await transcribe(token(), new Blob(chunks, { type: rec.mimeType }));
        if (text) onText(text);
        else onError("Ses anlaşılamadı. Biraz daha yüksek sesle tekrar dene.");
      } catch {
        onError("Ses yazıya çevrilemedi. Biraz sonra tekrar dene ya da yazarak sor.");
      } finally {
        setState("idle");
      }
    };
    rec.start();
    setState("recording");
    timer.current = setTimeout(() => rec.state === "recording" && rec.stop(), MAX_RECORDING_MS);
  };

  const label = {
    idle: "Sesle sor",
    asking: "Mikrofon izni bekleniyor…",
    recording: "Kaydı bitir",
    transcribing: "Çevriliyor…",
  }[state];
  return (
    <button
      type="button"
      onClick={() => (state === "recording" ? recorder.current?.stop() : start())}
      disabled={disabled || state === "transcribing" || state === "asking"}
      aria-pressed={state === "recording"}
      aria-label={label}
      title={label}
      className={`h-11 shrink-0 rounded-lg border px-3 text-sm font-medium disabled:opacity-40 ${
        state === "recording"
          ? "animate-pulse border-red-500 bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300"
          : "border-border text-muted hover:border-accent"
      }`}
    >
      {state === "idle" ? "🎤" : state === "recording" ? "● Kaydı bitir" : label}
    </button>
  );
}
