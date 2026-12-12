"use client";

import { useEffect, useRef, useState } from "react";
import { formatWait, retryAllowedAt } from "@/lib/tutor";
import { twinVideo } from "@/lib/twin";
import { useCountdown } from "@/components/voice-controls";

/**
 * Renders one stored answer as the professor's AI talking avatar and plays it inline. The AI
 * labels are always shown under the player. Rendering takes about a minute, so the download can
 * be cancelled, and leaving the chat aborts it and releases the video.
 */
export function TwinVideoButton({
  messageId,
  token,
  videoLabel,
  voiceLabel,
  onAuthError,
}: {
  messageId: string;
  token: () => string;
  videoLabel: string;
  voiceLabel: string;
  onAuthError: (error: unknown) => void;
}) {
  const [state, setState] = useState<"idle" | "loading" | "open" | "error">("idle");
  const [src, setSrc] = useState<string | null>(null);
  const [truncated, setTruncated] = useState(false);
  const [wait, startWait] = useCountdown();
  const objectUrl = useRef<string | null>(null);
  const download = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      download.current?.abort();
      download.current = null;
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = null;
    },
    [],
  );

  const cancel = () => {
    download.current?.abort();
    download.current = null;
    setState("idle");
  };

  const open = async () => {
    // One request at a time: the ref is set before the first await, so a double click is ignored.
    if (download.current || wait > 0) return;
    if (objectUrl.current) {
      setState("open");
      return;
    }
    const abort = new AbortController();
    download.current = abort;
    setState("loading");
    try {
      const video = await twinVideo(token(), messageId, abort.signal);
      if (abort.signal.aborted) return;
      download.current = null;
      objectUrl.current = URL.createObjectURL(video.blob);
      setSrc(objectUrl.current);
      setTruncated(video.truncated);
      setState("open");
    } catch (error) {
      if (abort.signal.aborted) return;
      download.current = null;
      onAuthError(error);
      const until = retryAllowedAt(error);
      startWait(until);
      setState(until ? "idle" : "error");
    }
  };

  const status =
    wait > 0
      ? `Video isteği sınırına ulaştın. ${formatWait(wait)} sonra tekrar deneyebilirsin.`
      : state === "error"
        ? "Video şu an oluşturulamadı."
        : state === "loading"
          ? "Video hazırlanıyor… (1-3 dk sürebilir)"
          : null;
  const button = "rounded-full border border-border px-3 py-1 font-medium text-foreground hover:border-accent";
  return (
    <div className="mt-2 flex flex-col gap-2 text-[13px] text-muted">
      <div className="flex flex-wrap items-center gap-2">
        {state === "loading" ? (
          <button type="button" onClick={cancel} className={button}>
            İptal
          </button>
        ) : state === "open" ? (
          <button type="button" onClick={() => setState("idle")} className={button}>
            ■ Videoyu kapat
          </button>
        ) : (
          <button
            type="button"
            onClick={open}
            disabled={wait > 0}
            className={`${button} disabled:cursor-not-allowed disabled:opacity-50`}
          >
            ▶ Videolu dinle
          </button>
        )}
        {status && <span role="status">{status}</span>}
      </div>
      {state === "open" && src && (
        <figure className="flex max-w-sm flex-col gap-1.5">
          <video
            src={src}
            controls
            playsInline
            autoPlay
            className="w-full rounded-xl border border-border bg-black"
          />
          <figcaption className="flex flex-col gap-0.5">
            <span>{videoLabel}</span>
            <span>{voiceLabel}</span>
            {truncated && <span>Video cevabın ilk kısmını anlatıyor.</span>}
          </figcaption>
        </figure>
      )}
    </div>
  );
}
