import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { speech, transcribe, voiceConfig } from "@/lib/voice";

const respond = (status: number, body: unknown = {}) =>
  vi.fn(async () => new Response(JSON.stringify(body), { status }));

afterEach(() => vi.unstubAllGlobals());

describe("voiceConfig", () => {
  it("returns what the server offers", async () => {
    const config = { speech_input: true, speech_output: true, voice_label: "Yapay ses" };
    vi.stubGlobal("fetch", respond(200, config));
    await expect(voiceConfig("t")).resolves.toEqual(config);
  });

  it.each([403, 503])("hides voice when the server answers %i", async (status) => {
    vi.stubGlobal("fetch", respond(status));
    await expect(voiceConfig("t")).resolves.toEqual({
      speech_input: false,
      speech_output: false,
      voice_label: null,
    });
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
  it("fails with a typed error when synthesis is unavailable", async () => {
    vi.stubGlobal("fetch", respond(503));
    await expect(speech("t", "m")).rejects.toBeInstanceOf(ApiError);
  });
});
