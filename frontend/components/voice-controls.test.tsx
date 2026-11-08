// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { ListenButton, MicButton } from "@/components/voice-controls";

/** Synthetic microphone: no real audio device, one track per stream. */
function fakeStream() {
  const track = { stop: vi.fn() };
  return { stream: { getTracks: () => [track] } as unknown as MediaStream, track };
}

class FakeRecorder {
  static instances: FakeRecorder[] = [];
  static fail: "constructor" | "start" | null = null;
  state: RecordingState = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor() {
    if (FakeRecorder.fail === "constructor") throw new DOMException("unsupported", "NotSupportedError");
    FakeRecorder.instances.push(this);
  }
  start() {
    if (FakeRecorder.fail === "start") throw new DOMException("busy", "InvalidStateError");
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    queueMicrotask(() => {
      this.ondataavailable?.({ data: new Blob(["synthetic speech"], { type: "audio/webm" }) });
      this.onstop?.();
    });
  }
}

const json = (status: number, body: unknown = {}, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });
const flush = () => act(async () => {});

let getUserMedia: ReturnType<typeof vi.fn>;
let fetchMock: ReturnType<typeof vi.fn>;
let mic: ReturnType<typeof fakeStream>;

beforeEach(() => {
  FakeRecorder.instances = [];
  FakeRecorder.fail = null;
  mic = fakeStream();
  getUserMedia = vi.fn(async () => mic.stream);
  fetchMock = vi.fn(async () => json(200, { text: "merhaba" }));
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  vi.stubGlobal("fetch", fetchMock);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
  URL.createObjectURL = vi.fn(() => "blob:answer-audio");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function renderMic() {
  const props = { onText: vi.fn(), onError: vi.fn(), onAuthError: vi.fn() };
  const view = render(<MicButton token={() => "t"} disabled={false} {...props} />);
  return { ...view, ...props };
}

async function startRecording() {
  fireEvent.click(screen.getByRole("button", { name: "Sesle sor" }));
  await screen.findByRole("button", { name: "● Kaydı bitir" });
}

describe("MicButton", () => {
  it("uploads a finished recording once, uncached, and returns the transcript", async () => {
    const { onText } = renderMic();
    await startRecording();

    fireEvent.click(screen.getByRole("button", { name: "● Kaydı bitir" }));

    await waitFor(() => expect(onText).toHaveBeenCalledWith("merhaba"));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/voice/transcribe");
    expect(init.cache).toBe("no-store");
    expect(mic.track.stop).toHaveBeenCalled();
  });

  it("discards a cancelled recording without sending it", async () => {
    const { onText } = renderMic();
    await startRecording();

    fireEvent.click(screen.getByRole("button", { name: "İptal" }));
    await flush();

    expect(fetchMock).not.toHaveBeenCalled();
    expect(onText).not.toHaveBeenCalled();
    expect(mic.track.stop).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Sesle sor" })).toBeTruthy();
  });

  it("does not upload when the chat closes during a recording", async () => {
    const { unmount } = renderMic();
    await startRecording();

    unmount();
    await flush();

    expect(FakeRecorder.instances[0]!.state).toBe("inactive");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(mic.track.stop).toHaveBeenCalled();
  });

  it("stops a stream granted after the chat closed with the permission prompt open", async () => {
    let grant!: (stream: MediaStream) => void;
    getUserMedia.mockReturnValue(new Promise((resolve) => (grant = resolve)));
    const { unmount } = renderMic();
    fireEvent.click(screen.getByRole("button", { name: "Sesle sor" }));

    unmount();
    grant(mic.stream);
    await flush();

    expect(mic.track.stop).toHaveBeenCalled();
    expect(FakeRecorder.instances).toHaveLength(0);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("starts only one recording on a double click", async () => {
    renderMic();
    const button = screen.getByRole("button", { name: "Sesle sor" });

    act(() => {
      button.click();
      button.click();
    });
    await screen.findByRole("button", { name: "● Kaydı bitir" });

    expect(getUserMedia).toHaveBeenCalledTimes(1);
    expect(FakeRecorder.instances).toHaveLength(1);
  });

  it("explains when the browser cannot record, without asking for the microphone", async () => {
    vi.stubGlobal("MediaRecorder", undefined);
    const { onError } = renderMic();

    fireEvent.click(screen.getByRole("button", { name: "Sesle sor" }));

    expect(onError).toHaveBeenCalledWith(expect.stringContaining("desteklemiyor"));
    expect(getUserMedia).not.toHaveBeenCalled();
  });

  it.each(["constructor", "start"] as const)("releases the microphone when MediaRecorder %s fails", async (step) => {
    FakeRecorder.fail = step;
    const { onError } = renderMic();

    fireEvent.click(screen.getByRole("button", { name: "Sesle sor" }));
    await waitFor(() => expect(onError).toHaveBeenCalledWith(expect.stringContaining("başlatılamadı")));

    expect(mic.track.stop).toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Sesle sor" })).toBeTruthy();
  });

  it("hands an expired session to the sign-in flow", async () => {
    fetchMock.mockResolvedValue(json(401));
    const { onAuthError } = renderMic();
    await startRecording();

    fireEvent.click(screen.getByRole("button", { name: "● Kaydı bitir" }));

    await waitFor(() => expect(onAuthError).toHaveBeenCalled());
    expect(onAuthError.mock.calls[0]![0]).toMatchObject({ status: 401, code: "unauthorized" });
  });

  it("keeps the microphone off until Retry-After passes after a 429", async () => {
    vi.useFakeTimers();
    fetchMock.mockResolvedValue(json(429, {}, { "Retry-After": "30" }));
    const { onError } = renderMic();
    fireEvent.click(screen.getByRole("button", { name: "Sesle sor" }));
    await act(() => vi.advanceTimersByTimeAsync(0));

    fireEvent.click(screen.getByRole("button", { name: "● Kaydı bitir" }));
    await act(() => vi.advanceTimersByTimeAsync(0));

    expect(onError).toHaveBeenCalledWith(expect.stringContaining("30 sn sonra tekrar deneyebilirsin"));
    const waiting = screen.getByRole("button", { name: "30 sn sonra tekrar sesle sorabilirsin" });
    expect((waiting as HTMLButtonElement).disabled).toBe(true);

    await act(() => vi.advanceTimersByTimeAsync(30_000));

    expect((screen.getByRole("button", { name: "Sesle sor" }) as HTMLButtonElement).disabled).toBe(false);
  });
});

function renderListen() {
  const onAuthError = vi.fn();
  const view = render(
    <ListenButton messageId="m1" token={() => "t"} voiceLabel="Genel Türkçe yapay ses" onAuthError={onAuthError} />,
  );
  return { ...view, onAuthError };
}

describe("ListenButton", () => {
  it("downloads uncached audio and releases its URL when the chat closes", async () => {
    fetchMock.mockResolvedValue(new Response("mp3", { status: 200 }));
    const { unmount } = renderListen();

    fireEvent.click(screen.getByRole("button", { name: "▶ Dinle" }));
    await screen.findByRole("button", { name: "■ Durdur" });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/voice/messages/m1/speech");
    expect(init.cache).toBe("no-store");
    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:answer-audio");
    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled();
  });

  it("cancels a download in flight when the chat closes and creates no URL", async () => {
    let signal!: AbortSignal;
    fetchMock.mockImplementation(
      (_url: string, init: RequestInit) =>
        new Promise((_, reject) => {
          signal = init.signal!;
          signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        }),
    );
    const { unmount } = renderListen();
    fireEvent.click(screen.getByRole("button", { name: "▶ Dinle" }));
    await screen.findByRole("button", { name: "Hazırlanıyor…" });

    unmount();
    await flush();

    expect(signal.aborted).toBe(true);
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });

  it("hands an expired session to the sign-in flow", async () => {
    fetchMock.mockResolvedValue(json(401));
    const { onAuthError } = renderListen();

    fireEvent.click(screen.getByRole("button", { name: "▶ Dinle" }));

    await waitFor(() => expect(onAuthError).toHaveBeenCalled());
    expect(onAuthError.mock.calls[0]![0]).toBeInstanceOf(ApiError);
    expect(onAuthError.mock.calls[0]![0]).toMatchObject({ status: 401 });
  });

  it("disables listening until Retry-After passes after a 429, keeping the voice label", async () => {
    vi.useFakeTimers();
    fetchMock.mockResolvedValue(json(429, {}, { "Retry-After": "30" }));
    renderListen();

    fireEvent.click(screen.getByRole("button", { name: "▶ Dinle" }));
    await act(() => vi.advanceTimersByTimeAsync(0));

    expect(screen.getByRole("status").textContent).toContain("30 sn sonra tekrar dinleyebilirsin");
    expect(screen.getByText("Genel Türkçe yapay ses")).toBeTruthy();
    expect((screen.getByRole("button", { name: "▶ Dinle" }) as HTMLButtonElement).disabled).toBe(true);

    await act(() => vi.advanceTimersByTimeAsync(30_000));

    expect((screen.getByRole("button", { name: "▶ Dinle" }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.queryByRole("status")).toBeNull();
  });
});
