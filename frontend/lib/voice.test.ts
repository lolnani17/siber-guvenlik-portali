import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { speech, transcribe, voiceConfig } from "@/lib/voice";

const respond = (status: number, body: unknown = {}, headers: Record<string, string> = {}) =>
  vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async () => new Response(JSON.stringify(body), { status, headers }));

afterEach(() => vi.unstubAllGlobals());

describe("voiceConfig", () => {
  it("returns what the server offers", async () => {
    const config = { speech_input: true, speech_output: true, voice_label: "Yapay ses" };
    const fetchMock = respond(200, config);
    vi.stubGlobal("fetch", fetchMock);
    await expect(voiceConfig("t", "c/1")).resolves.toEqual(config);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/voice/config?course_id=c%2F1");
  });

  it.each([403, 503])("hides voice when the server answers %i", async (status) => {
    vi.stubGlobal("fetch", respond(status));
    await expect(voiceConfig("t")).resolves.toEqual({
      speech_input: false,
      speech_output: false,
      voice_label: null,
    });
  });

  it("reports an expired session instead of hiding voice", async () => {
    vi.stubGlobal("fetch", respond(401));
    await expect(voiceConfig("t")).rejects.toMatchObject({ status: 401, code: "unauthorized" });
  });

  it("hides voice when the network fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("offline"))));
    await expect(voiceConfig("t")).resolves.toMatchObject({ speech_input: false });
  });
});

describe("transcribe", () => {
  it("sends the recording as a raw audio body with the token", async () => {
    const fetchMock = respond(200, { text: "merhaba" });
    vi.stubGlobal("fetch", fetchMock);
    const recording = new Blob(["ses"], { type: "audio/webm" });

    await expect(transcribe("t", recording)).resolves.toBe("merhaba");

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/voice/transcribe");
    expect(init.body).toBe(recording);
    expect(init.headers).toMatchObject({ Authorization: "Bearer t", "Content-Type": "audio/webm" });
  });

  it("reports an expired session so the app can sign in again", async () => {
    vi.stubGlobal("fetch", respond(401));
    await expect(transcribe("t", new Blob(["x"]))).rejects.toMatchObject({ code: "unauthorized" });
  });
});

describe("speech", () => {
  it("never uses the HTTP cache and can be cancelled", async () => {
    const fetchMock = respond(200);
    vi.stubGlobal("fetch", fetchMock);
    const abort = new AbortController();

    await speech("t", "m", abort.signal);

    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/voice/messages/m/speech");
    expect(init).toMatchObject({ cache: "no-store", signal: abort.signal });
  });

  it("carries Retry-After on a 429", async () => {
    vi.stubGlobal("fetch", respond(429, {}, { "Retry-After": "30" }));
    await expect(speech("t", "m")).rejects.toMatchObject({ status: 429, code: "voice_rate_limited", retryAfter: 30 });
  });

  it("fails with a typed error when synthesis is unavailable", async () => {
    vi.stubGlobal("fetch", respond(503));
    await expect(speech("t", "m")).rejects.toBeInstanceOf(ApiError);
  });
});
