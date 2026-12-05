"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { errorWithWait, formatWait, retryAllowedAt } from "@/lib/tutor";
import { MAX_RECORDING_MS, speech, transcribe } from "@/lib/voice";

/** Milliseconds left on a server Retry-After, re-rendered every second while waiting. */
export function useCountdown(): [number, (until: number | null) => void] {
  const [clock, setClock] = useState<{ until: number; now: number } | null>(null);
  const waiting = clock !== null && clock.now < clock.until;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => setClock((c) => c && { ...c, now: Date.now() }), 1000);
    return () => clearInterval(timer);
  }, [waiting]);
  const start = useCallback(
    (until: number | null) => setClock(until === null ? null : { until, now: Date.now() }),
    [],
  );
  return [waiting ? clock.until - clock.now : 0, start];
}

/** Plays one stored answer through the server's text-to-speech; click again to stop. */
export function ListenButton({
  messageId,
  token,
  voiceLabel,
  autoPlay = false,
  onAuthError,
}: {
  messageId: string;
  token: () => string;
  voiceLabel: string;
  /** Voice conversation mode: read the answer aloud as soon as it arrives. */
  autoPlay?: boolean;
  onAuthError: (error: unknown) => void;
}) {
  const [state, setState] = useState<"idle" | "loading" | "playing" | "error">("idle");
  const [wait, startWait] = useCountdown();
  const player = useRef<HTMLAudioElement>(null);
  const objectUrl = useRef<string | null>(null);
  const download = useRef<AbortController | null>(null);

  // Leaving the chat stops playback, cancels a download in flight and releases the audio.
  useEffect(() => {
    const element = player.current;
    return () => {
      download.current?.abort();
      element?.pause();
      element?.removeAttribute("src");
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = null;
    };
  }, []);

  const toggle = async () => {
    const element = player.current;
    if (!element || state === "loading" || wait > 0) return;
    if (state === "playing") {
      element.pause();
      setState("idle");
      return;
    }
    const abort = new AbortController();
    try {
      if (!objectUrl.current) {
        setState("loading");
        download.current = abort;
        const audio = await speech(token(), messageId, abort.signal);
        if (abort.signal.aborted) return;
        download.current = null;
        objectUrl.current = URL.createObjectURL(audio);
        element.src = objectUrl.current;
      }
      element.currentTime = 0;
      await element.play();
      setState("playing");
    } catch (error) {
      if (abort.signal.aborted) return;
      download.current = null;
      onAuthError(error);
      const until = retryAllowedAt(error);
      startWait(until);
      setState(until ? "idle" : "error");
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

  const status =
    wait > 0
      ? `Ses isteği sınırına ulaştın. ${formatWait(wait)} sonra tekrar dinleyebilirsin.`
      : state === "error"
        ? "Ses şu an oluşturulamadı."
        : null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-[13px] text-muted">
      <button
        type="button"
        onClick={toggle}
        disabled={wait > 0}
        aria-pressed={state === "playing"}
        className="rounded-full border border-border px-3 py-1 font-medium text-foreground hover:border-accent disabled:cursor-not-allowed disabled:opacity-50"
      >
        {state === "loading" ? "Hazırlanıyor…" : state === "playing" ? "■ Durdur" : "▶ Dinle"}
      </button>
      <span>{voiceLabel}</span>
      {status && <span role="status">{status}</span>}
      <audio ref={player} onEnded={() => setState("idle")} hidden />
    </div>
  );
}

type Recording = {
  stream: MediaStream | null;
  recorder: MediaRecorder | null;
  timer?: ReturnType<typeof setTimeout>;
  upload: AbortController;
  /** Set when the student cancels or leaves the chat: the audio must never be sent. */
  cancelled: boolean;
};

const stopTracks = (stream: MediaStream | null) => stream?.getTracks().forEach((t) => t.stop());

/**
 * Records a spoken question and hands back its transcript, which goes into the message box so
 * the student can check it before sending. Recording stops on "Kaydı bitir" or after 60 s;
 * "İptal" and leaving the chat discard it without uploading.
 */
export function MicButton({
  token,
  disabled,
  onText,
  onError,
  onAuthError,
}: {
  token: () => string;
  disabled: boolean;
  onText: (text: string) => void;
  onError: (message: string) => void;
  onAuthError: (error: unknown) => void;
}) {
  const [state, setState] = useState<"idle" | "asking" | "recording" | "transcribing">("idle");
  const [wait, startWait] = useCountdown();
  // Set before the permission prompt opens, so it also blocks a second recording on a double click.
  const current = useRef<Recording | null>(null);

  const discard = useCallback(() => {
    const recording = current.current;
    if (!recording) return;
    current.current = null;
    recording.cancelled = true; // checked by onstop, which fires after stop()
    clearTimeout(recording.timer);
    recording.upload.abort();
    if (recording.recorder?.state === "recording") recording.recorder.stop();
    stopTracks(recording.stream);
  }, []);

  useEffect(() => discard, [discard]);

  const cancel = () => {
    discard();
    setState("idle");
  };

  const finish = () => {
    const recording = current.current;
    if (recording?.recorder?.state !== "recording") return;
    clearTimeout(recording.timer);
    setState("transcribing");
    recording.recorder.stop();
  };

  const upload = async (recording: Recording, audio: Blob) => {
    stopTracks(recording.stream);
    if (recording.cancelled) return;
    try {
      const text = await transcribe(token(), audio, recording.upload.signal);
      if (recording.cancelled) return;
      if (text) onText(text);
      else onError("Ses anlaşılamadı. Biraz daha yüksek sesle tekrar dene.");
    } catch (error) {
      if (recording.cancelled) return;
      onAuthError(error);
      const until = retryAllowedAt(error);
      startWait(until);
      onError(
        until
          ? errorWithWait("Kısa sürede çok fazla ses isteği gönderildi.", error)
          : "Ses yazıya çevrilemedi. Biraz sonra tekrar dene ya da yazarak sor.",
      );
    } finally {
      if (current.current === recording) {
        current.current = null;
        setState("idle");
      }
    }
  };

  const start = async () => {
    if (current.current) return;
    if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      onError("Bu tarayıcı ses kaydını desteklemiyor. Soruyu yazarak sorabilirsin.");
      return;
    }
    const recording: Recording = { stream: null, recorder: null, upload: new AbortController(), cancelled: false };
    current.current = recording;
    setState("asking"); // the browser's permission prompt may stay open for a while
    try {
      recording.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      if (recording.cancelled) return;
      current.current = null;
      setState("idle");
      onError("Mikrofona erişilemedi. Tarayıcıda mikrofon izni ver.");
      return;
    }
    if (recording.cancelled) {
      stopTracks(recording.stream); // the chat closed while the prompt was open
      return;
    }
    const chunks: Blob[] = [];
    try {
      const recorder = new MediaRecorder(recording.stream);
      recording.recorder = recorder;
      recorder.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      recorder.onstop = () => void upload(recording, new Blob(chunks, { type: recorder.mimeType }));
      recorder.start();
    } catch {
      discard();
      setState("idle");
      onError("Ses kaydı başlatılamadı. Soruyu yazarak sorabilirsin.");
      return;
    }
    setState("recording");
    recording.timer = setTimeout(finish, MAX_RECORDING_MS);
  };

  if (state === "recording") {
    return (
      <div className="flex shrink-0 gap-1.5">
        <button
          type="button"
          onClick={cancel}
          className="h-9 rounded-lg border border-border px-3 text-sm font-medium text-muted hover:border-accent"
        >
          İptal
        </button>
        <button
          type="button"
          onClick={finish}
          aria-pressed
          className="h-9 animate-pulse rounded-lg border border-red-500 bg-red-50 px-3 text-sm font-medium text-red-700 dark:bg-red-950 dark:text-red-300"
        >
          ● Kaydı bitir
        </button>
      </div>
    );
  }

  const label =
    wait > 0
      ? `${formatWait(wait)} sonra tekrar sesle sorabilirsin`
      : { idle: "Sesle sor", asking: "Mikrofon izni bekleniyor…", transcribing: "Çevriliyor…" }[state];
  return (
    <button
      type="button"
      onClick={start}
      disabled={disabled || state !== "idle" || wait > 0}
      aria-label={label}
      title={label}
      className="h-9 shrink-0 rounded-lg border border-border px-3 text-sm font-medium text-muted hover:border-accent disabled:opacity-40"
    >
      {wait > 0 ? formatWait(wait) : state === "idle" ? "🎤" : label}
    </button>
  );
}
