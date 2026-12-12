// The professor's AI talking avatar (backend app/twin): a stored answer rendered as an MP4 with
// the spoken answer. Rendering is slow (about a minute on a GPU), so callers must allow cancelling.

import { ApiError } from "@/lib/api";

export type TwinConfig = {
  video_output: boolean;
  /** Says the video is AI-generated; always shown next to the player. */
  video_label: string | null;
  /** Whose voice the video speaks in; always shown next to the player. */
  voice_label: string | null;
};

export type TwinVideo = {
  blob: Blob;
  /** The answer was long and the video covers only its first sentences. */
  truncated: boolean;
};

const OFF: TwinConfig = { video_output: false, video_label: null, voice_label: null };

const CODES: Record<number, string> = { 401: "unauthorized", 429: "twin_rate_limited" };

async function call(token: string, path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/twin${path}`, {
      // A video of the student's own answer is personal; never keep it in the HTTP cache.
      cache: "no-store",
      ...init,
      headers: { Authorization: `Bearer ${token}`, ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "network_error");
  }
  if (!response.ok) {
    const retryAfter = Number(response.headers.get("Retry-After")) || null;
    throw new ApiError(response.status, CODES[response.status] ?? "twin_error", retryAfter);
  }
  return response;
}

/** The avatar is optional: a failure hides the button, but an expired session is reported. */
export async function twinConfig(token: string, courseId?: string): Promise<TwinConfig> {
  try {
    return (await (await call(token, courseId ? `/config?course_id=${encodeURIComponent(courseId)}` : "/config")).json()) as TwinConfig;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) throw error;
    return OFF;
  }
}

export async function twinVideo(token: string, messageId: string, signal?: AbortSignal): Promise<TwinVideo> {
  const response = await call(token, `/messages/${messageId}/video`, { signal });
  const truncated = response.headers.get("X-Twin-Truncated") === "true";
  return { blob: await response.blob(), truncated };
}
