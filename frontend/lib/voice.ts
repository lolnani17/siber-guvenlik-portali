// Voice for the digital twin (backend app/voice). Speech in: the browser records, the server
// transcribes locally. Speech out: the server reads a stored answer aloud.

import { ApiError } from "@/lib/api";

export type VoiceConfig = {
  speech_input: boolean;
  speech_output: boolean;
  /** Whose voice answers are read in; always shown next to the player. */
  voice_label: string | null;
};

const OFF: VoiceConfig = { speech_input: false, speech_output: false, voice_label: null };

const CODES: Record<number, string> = { 401: "unauthorized", 429: "voice_rate_limited" };

async function call(token: string, path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/voice${path}`, {
      // Audio and transcripts are personal; never keep them in the browser's HTTP cache.
      cache: "no-store",
      ...init,
      headers: { Authorization: `Bearer ${token}`, ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "network_error");
  }
  if (!response.ok) {
    const retryAfter = Number(response.headers.get("Retry-After")) || null;
    throw new ApiError(response.status, CODES[response.status] ?? "voice_error", retryAfter);
  }
  return response;
}

/** Voice features are optional: a failure hides the buttons, but an expired session is reported. */
export async function voiceConfig(token: string, courseId?: string): Promise<VoiceConfig> {
  try {
    return (await (await call(token, courseId ? `/config?course_id=${encodeURIComponent(courseId)}` : "/config")).json()) as VoiceConfig;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) throw error;
    return OFF;
  }
}

export async function transcribe(token: string, recording: Blob, signal?: AbortSignal): Promise<string> {
  const response = await call(token, "/transcribe", {
    method: "POST",
    headers: { "Content-Type": recording.type || "audio/webm" },
    body: recording,
    signal,
  });
  return ((await response.json()) as { text: string }).text;
}

export async function speech(token: string, messageId: string, signal?: AbortSignal): Promise<Blob> {
  return (await call(token, `/messages/${messageId}/speech`, { signal })).blob();
}

export const MAX_RECORDING_MS = 60_000;
