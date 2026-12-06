// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { TwinVideoButton } from "@/components/twin-video";

const json = (status: number, body: unknown = {}, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });
const mp4 = (truncated = false) =>
  new Response("mp4", { status: 200, headers: { "Content-Type": "video/mp4", "X-Twin-Truncated": String(truncated) } });
const flush = () => act(async () => {});

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchMock = vi.fn(async () => mp4());
  vi.stubGlobal("fetch", fetchMock);
  URL.createObjectURL = vi.fn(() => "blob:answer-video");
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

function renderTwin() {
  const onAuthError = vi.fn();
  const view = render(
    <TwinVideoButton
      messageId="m1"
      token={() => "t"}
      videoLabel="Yapay zekâ ile üretilmiş video"
      voiceLabel="Genel Türkçe yapay ses"
      onAuthError={onAuthError}
    />,
  );
  return { ...view, onAuthError };
}

const start = () => fireEvent.click(screen.getByRole("button", { name: "▶ Videolu dinle" }));

describe("TwinVideoButton", () => {
  it("plays the uncached video inline with both AI labels and releases it when the chat closes", async () => {
    const { container, unmount } = renderTwin();

    start();
    await screen.findByRole("button", { name: "■ Videoyu kapat" });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/twin/messages/m1/video");
    expect(init.cache).toBe("no-store");
    const video = container.querySelector("video")!;
    expect(video.getAttribute("src")).toBe("blob:answer-video");
    expect(video.hasAttribute("controls")).toBe(true);
    expect(screen.getByText("Yapay zekâ ile üretilmiş video")).toBeTruthy();
    expect(screen.getByText("Genel Türkçe yapay ses")).toBeTruthy();
    expect(screen.queryByText("Video cevabın ilk kısmını anlatıyor.")).toBeNull();

    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:answer-video");
  });

  it("says when the video covers only the first part of a long answer", async () => {
    fetchMock.mockResolvedValue(mp4(true));
    renderTwin();

    start();

    expect(await screen.findByText("Video cevabın ilk kısmını anlatıyor.")).toBeTruthy();
  });

  it("explains the wait, sends one request on a double click, and can be cancelled", async () => {
    let signal!: AbortSignal;
    fetchMock.mockImplementation(
      (_url: string, init: RequestInit) =>
        new Promise((_, reject) => {
          signal = init.signal!;
          signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        }),
    );
    renderTwin();
    const button = screen.getByRole("button", { name: "▶ Videolu dinle" });
    act(() => {
      button.click();
      button.click();
    });

    expect((await screen.findByRole("status")).textContent).toContain("Video hazırlanıyor… (1-3 dk sürebilir)");
    expect(fetchMock).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "İptal" }));
    await flush();

    expect(signal.aborted).toBe(true);
    expect(URL.createObjectURL).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "▶ Videolu dinle" })).toBeTruthy();
  });

  it("cancels a render in flight when the chat closes and creates no URL", async () => {
    let signal!: AbortSignal;
    let finish!: (response: Response) => void;
    fetchMock.mockImplementation((_url: string, init: RequestInit) => {
      signal = init.signal!;
      return new Promise((resolve) => (finish = resolve));
    });
    const { unmount } = renderTwin();
    start();
    await screen.findByRole("button", { name: "İptal" });

    unmount();
    finish(mp4()); // the server answers anyway: the video must not be kept
    await flush();

    expect(signal.aborted).toBe(true);
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });

  it("hands an expired session to the sign-in flow", async () => {
    fetchMock.mockResolvedValue(json(401));
    const { onAuthError } = renderTwin();

    start();

    await waitFor(() => expect(onAuthError).toHaveBeenCalled());
    expect(onAuthError.mock.calls[0]![0]).toBeInstanceOf(ApiError);
    expect(onAuthError.mock.calls[0]![0]).toMatchObject({ status: 401 });
  });

  it("disables the video until Retry-After passes after a 429", async () => {
    vi.useFakeTimers();
    fetchMock.mockResolvedValue(json(429, {}, { "Retry-After": "30" }));
    renderTwin();

    start();
    await act(() => vi.advanceTimersByTimeAsync(0));

    expect(screen.getByRole("status").textContent).toContain("30 sn sonra tekrar deneyebilirsin");
    expect((screen.getByRole("button", { name: "▶ Videolu dinle" }) as HTMLButtonElement).disabled).toBe(true);

    await act(() => vi.advanceTimersByTimeAsync(30_000));

    expect((screen.getByRole("button", { name: "▶ Videolu dinle" }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("says when the avatar is unavailable", async () => {
    fetchMock.mockResolvedValue(json(503));
    renderTwin();

    start();

    // The "preparing" status shows first; wait for the error rather than take the first status.
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe("Video şu an oluşturulamadı."),
    );
  });
});
