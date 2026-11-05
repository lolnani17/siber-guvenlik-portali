// Voice for the digital twin (backend app/voice). Speech in: the browser records, the server
// transcribes locally. Speech out: the server reads a stored answer aloud.

import { ApiError } from "@/lib/tutor";

export type VoiceConfig = {
  speech_input: boolean;
  speech_output: boolean;
  /** Whose voice answers are read in; always shown next to the player. */
  voice_label: string | null;
};

const OFF: VoiceConfig = { speech_input: false, speech_output: false, voice_label: null };

async function call(token: string, path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/voice${path}`, {
      ...init,
      headers: { Authorization: `Bearer ${token}`, ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "network_error");
  }
  if (!response.ok) {
    throw new ApiError(response.status, response.status === 401 ? "unauthorized" : "voice_error");
  }
  return response;
}

/** Voice features are optional: any failure simply hides the buttons. */
export async function voiceConfig(token: string): Promise<VoiceConfig> {
  try {
    return (await (await call(token, "/config")).json()) as VoiceConfig;
  } catch {
    return OFF;
  }
}

export async function transcribe(token: string, recording: Blob): Promise<string> {
  const response = await call(token, "/transcribe", {
    method: "POST",
    headers: { "Content-Type": recording.type || "audio/webm" },
    body: recording,
  });
  return ((await response.json()) as { text: string }).text;
}

export async function speech(token: string, messageId: string): Promise<Blob> {
  return (await call(token, `/messages/${messageId}/speech`)).blob();
}

export const MAX_RECORDING_MS = 60_000;
