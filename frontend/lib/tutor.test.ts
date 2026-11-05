import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import {
  canReuseRequestId,
  type Conversation,
  groupThreads,
  linkCitations,
  messages,
  prependOlder,
  sendMessage,
  sortMessages,
  sourceLabel,
  type TutorMessage,
} from "@/lib/tutor";

const message = (turn: number, role: TutorMessage["role"]): TutorMessage => ({
  id: `${turn}-${role}`,
  turn_index: turn,
  role,
  mode: null,
  content: "",
  status: "completed",
  created_at: "2026-11-05T10:00:00Z",
});

describe("linkCitations", () => {
  it("turns [n] marks into citation anchors", () => {
    // Arrange
    const text = "Kalıp derlenir.[1] Tablo adları parametre olamaz [12].";
    // Act
    const linked = linkCitations(text);
    // Assert
    expect(linked).toBe("Kalıp derlenir.[1](#kaynak-1) Tablo adları parametre olamaz [12](#kaynak-12).");
  });

  it("leaves three-digit brackets alone", () => {
    expect(linkCitations("[100]")).toBe("[100]");
  });
});

describe("sourceLabel", () => {
  it("joins title, section and page when present", () => {
    const label = sourceLabel({ document_id: "d", chunk_id: "c", title: "Ders notu", section: "6.3", page: 47 });
    expect(label).toBe("Ders notu, 6.3, s. 47");
  });

  it("falls back to the title alone", () => {
    const label = sourceLabel({ document_id: "d", chunk_id: "c", title: "Ders notu", section: null, page: null });
    expect(label).toBe("Ders notu");
  });
});

describe("sortMessages", () => {
  it("orders by turn with the student's message before the answer", () => {
    // Arrange
    const items = [message(2, "assistant"), message(1, "assistant"), message(2, "user"), message(1, "user")];
    // Act
    const sorted = sortMessages(items).map((m) => m.id);
    // Assert
    expect(sorted).toEqual(["1-user", "1-assistant", "2-user", "2-assistant"]);
  });
});

describe("canReuseRequestId", () => {
  it.each([
    [new ApiError(0, "network_error"), true],
    [new ApiError(503, "tutor_provider_unavailable"), true],
    [new ApiError(429, "tutor_rate_limited"), true],
    [new ApiError(0, "pending_timeout"), true],
    [new ApiError(504, "tutor_provider_timeout"), false],
    [new ApiError(502, "tutor_provider_error"), false],
    [new ApiError(409, "idempotency_key_reused"), false],
    [new TypeError("boom"), true],
  ])("decides for %s", (error, expected) => {
    expect(canReuseRequestId(error)).toBe(expected);
  });
});

describe("groupThreads", () => {
  it("groups conversations by last activity relative to now", () => {
    // Arrange
    const now = new Date(2026, 10, 5, 15, 0);
    const thread = (id: string, at: Date): Conversation => ({
      id,
      course_id: "c",
      title: id,
      created_at: at.toISOString(),
      last_message_at: at.toISOString(),
    });
    const threads = [
      thread("bugun", new Date(2026, 10, 5, 9, 30)),
      thread("dun", new Date(2026, 10, 4, 22, 0)),
      thread("eski", new Date(2026, 9, 29, 12, 0)),
    ];
    // Act
    const groups = groupThreads(threads, now).map(([label, list]) => [label, list.map((t) => t.id)]);
    // Assert
    expect(groups).toEqual([
      ["Bugün", ["bugun"]],
      ["Dün", ["dun"]],
      ["Daha önce", ["eski"]],
    ]);
  });
});

describe("messages", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("asks for the page before the cursor and returns the next cursor", async () => {
    // Arrange
    const fetch = vi.fn<(url: string) => Promise<Response>>(
      async () =>
        new Response(
          JSON.stringify({ conversation_id: "c", items: [message(3, "assistant"), message(3, "user")], limit: 50, next_before_id: "m2" }),
        ),
    );
    vi.stubGlobal("fetch", fetch);
    // Act
    const page = await messages("t", "c", "m5");
    // Assert
    expect(fetch.mock.calls[0]![0]).toBe("/api/v1/tutor/conversations/c/messages?limit=50&before_id=m5");
    expect(page.items.map((m) => m.id)).toEqual(["3-user", "3-assistant"]);
    expect(page.nextBeforeId).toBe("m2");
  });
});

describe("prependOlder", () => {
  it("puts older messages first and keeps the copy already on screen", () => {
    // Arrange
    const older = [{ id: "1", v: "old" }, { id: "2", v: "old" }];
    const current = [{ id: "2", v: "live" }, { id: "3", v: "live" }];
    // Act
    const merged = prependOlder(older, current);
    // Assert
    expect(merged).toEqual([{ id: "1", v: "old" }, { id: "2", v: "live" }, { id: "3", v: "live" }]);
  });
});

describe("sendMessage", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
    new Response(JSON.stringify(body), { status, headers });
  const page = (assistant: TutorMessage) => json(200, { items: [message(1, "user"), assistant], next_before_id: null });

  it("polls the history after a 202 and returns the finished turn, failed or not", async () => {
    // Arrange
    vi.useFakeTimers();
    const failed = { ...message(1, "assistant"), status: "failed" as const, retryable: false, error_code: "tutor_provider_timeout" };
    const fetch = vi
      .fn<(url: string) => Promise<Response>>()
      .mockResolvedValueOnce(json(202, { assistant_message_id: "1-assistant", status: "pending" }, { "Retry-After": "1" }))
      .mockResolvedValueOnce(page({ ...message(1, "assistant"), status: "pending" }))
      .mockResolvedValueOnce(page(failed));
    vi.stubGlobal("fetch", fetch);
    // Act
    const result = sendMessage(() => "t", "c", "r", "answer_question", "Soru");
    await vi.advanceTimersByTimeAsync(5000);
    // Assert
    await expect(result).resolves.toMatchObject({ status: "failed", retryable: false });
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("gives up polling with a resendable error instead of a provider timeout", async () => {
    // Arrange
    vi.useFakeTimers();
    const fetch = vi
      .fn<(url: string) => Promise<Response>>()
      .mockResolvedValueOnce(json(202, { assistant_message_id: "1-assistant", status: "pending" }))
      .mockImplementation(async () => page({ ...message(1, "assistant"), status: "pending" }));
    vi.stubGlobal("fetch", fetch);
    // Act
    const result = sendMessage(() => "t", "c", "r", "answer_question", "Soru").catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(200_000);
    // Assert
    const error = await result;
    expect(error).toMatchObject({ status: 0, code: "pending_timeout" });
    expect(canReuseRequestId(error)).toBe(true);
  });
});
