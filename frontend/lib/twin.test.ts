import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { twinConfig, twinVideo } from "@/lib/twin";

const respond = (status: number, body: unknown = {}, headers: Record<string, string> = {}) =>
  vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () => new Response(typeof body === "string" ? body : JSON.stringify(body), { status, headers }),
  );

afterEach(() => vi.unstubAllGlobals());

describe("twinConfig", () => {
  it("returns what the server offers, uncached", async () => {
    const config = { video_output: true, video_label: "Yapay zekâ videosu", voice_label: "Yapay ses" };
    const fetchMock = respond(200, config);
    vi.stubGlobal("fetch", fetchMock);
    await expect(twinConfig("t", "c/1")).resolves.toEqual(config);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/twin/config?course_id=c%2F1");
    expect(init).toMatchObject({ cache: "no-store", headers: { Authorization: "Bearer t" } });
  });

  it.each([403, 404, 503])("hides the avatar when the server answers %i", async (status) => {
    vi.stubGlobal("fetch", respond(status));
    await expect(twinConfig("t")).resolves.toEqual({ video_output: false, video_label: null, voice_label: null });
  });

  it("reports an expired session instead of hiding the avatar", async () => {
    vi.stubGlobal("fetch", respond(401));
    await expect(twinConfig("t")).rejects.toMatchObject({ status: 401, code: "unauthorized" });
  });

  it("hides the avatar when the network fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("offline"))));
    await expect(twinConfig("t")).resolves.toMatchObject({ video_output: false });
  });
});

describe("twinVideo", () => {
  it("never uses the HTTP cache and can be cancelled", async () => {
    const fetchMock = respond(200, "mp4", { "X-Twin-Truncated": "false" });
    vi.stubGlobal("fetch", fetchMock);
    const abort = new AbortController();

    const video = await twinVideo("t", "m", abort.signal);

    expect(video.truncated).toBe(false);
    expect(await video.blob.text()).toBe("mp4");
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/twin/messages/m/video");
    expect(init).toMatchObject({ cache: "no-store", signal: abort.signal });
  });

  it("reports a video cut at a sentence end", async () => {
    vi.stubGlobal("fetch", respond(200, "mp4", { "X-Twin-Truncated": "true" }));
    await expect(twinVideo("t", "m")).resolves.toMatchObject({ truncated: true });
  });

  it("treats a missing truncation header as a full video", async () => {
    vi.stubGlobal("fetch", respond(200, "mp4"));
    await expect(twinVideo("t", "m")).resolves.toMatchObject({ truncated: false });
  });

  it("carries Retry-After on a 429", async () => {
    vi.stubGlobal("fetch", respond(429, {}, { "Retry-After": "30" }));
    const error = await twinVideo("t", "m").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, code: "twin_rate_limited", retryAfter: 30 });
  });

  it("reports an expired session so the app can sign in again", async () => {
    vi.stubGlobal("fetch", respond(401));
    await expect(twinVideo("t", "m")).rejects.toMatchObject({ status: 401, code: "unauthorized" });
  });

  it("fails with a typed error when the avatar is unavailable", async () => {
    vi.stubGlobal("fetch", respond(503));
    await expect(twinVideo("t", "m")).rejects.toMatchObject({ status: 503, code: "twin_error" });
  });
});
