import { afterEach, describe, expect, it, vi } from "vitest";
import { describeError, errorText, ApiError, request } from "@/lib/api";
import { createCourseErrorText, enrollErrorText, formatDay, homePathFor, isUuid } from "@/lib/courses";

describe("homePathFor", () => {
  it.each([
    [["teacher"], "/hoca"],
    [["admin"], "/hoca"],
    [["student"], "/dersler"],
    [[], "/dersler"],
  ])("sends roles %j to %s", (roles, path) => {
    expect(homePathFor(roles)).toBe(path);
  });
});

describe("isUuid", () => {
  it("accepts a UUID with surrounding spaces", () => {
    expect(isUuid("  af0d9198-14cf-4e69-938f-166cc218ea9d ")).toBe(true);
  });

  it("rejects names and partial IDs", () => {
    expect(isUuid("Elif Kaya")).toBe(false);
    expect(isUuid("af0d9198-14cf")).toBe(false);
  });
});

describe("formatDay", () => {
  // Arrange: a fixed "now" so the labels do not depend on when the test runs.
  const now = new Date(2026, 10, 5, 15, 0);

  it("labels today and yesterday with the time", () => {
    expect(formatDay(new Date(2026, 10, 5, 9, 5).toISOString(), now)).toBe("Bugün 09:05");
    expect(formatDay(new Date(2026, 10, 4, 21, 0).toISOString(), now)).toBe("Dün 21:00");
  });

  it("uses the date for older days", () => {
    expect(formatDay(new Date(2026, 9, 29, 12, 0).toISOString(), now)).toBe("29 Ekim");
  });
});

describe("errorText", () => {
  it("maps known API codes to Turkish messages", () => {
    expect(errorText("tutor_rate_limited")).toBe("Kullanım sınırına ulaştın. Biraz bekleyip tekrar dene.");
  });

  it("falls back to a generic message for unknown codes", () => {
    expect(errorText("something_new")).toBe("Bir şeyler ters gitti. Biraz sonra tekrar dene.");
    expect(describeError(new Error("x"))).toBe("Bir şeyler ters gitti. Biraz sonra tekrar dene.");
  });

  it("describes network failures", () => {
    expect(describeError(new ApiError(0, "network_error"))).toBe(
      "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene.",
    );
  });
});

describe("request", () => {
  afterEach(() => vi.unstubAllGlobals());

  const respond = (status: number, body: unknown, headers: Record<string, string> = {}) =>
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status, headers })));

  it("turns a 202 into a pending error carrying the assistant message to poll", async () => {
    // Arrange
    respond(202, { assistant_message_id: "a1", status: "pending" }, { "Retry-After": "3" });
    // Act
    const error = await request("t", "/tutor/x").catch((e: unknown) => e);
    // Assert
    expect(error).toMatchObject({ status: 202, code: "pending", retryAfter: 3, pendingMessageId: "a1" });
  });

  it("keeps the problem code of tutor errors", async () => {
    respond(409, { code: "idempotency_key_reused" });
    await expect(request("t", "/tutor/x")).rejects.toMatchObject({ status: 409, code: "idempotency_key_reused" });
  });

  it("falls back to the HTTP status for errors without a code", async () => {
    respond(404, { detail: "Course not found." });
    await expect(request("t", "/courses/x")).rejects.toMatchObject({ status: 404, code: "http_404" });
  });
});

describe("form error texts", () => {
  it("explains enrollment failures by status", () => {
    expect(enrollErrorText(new ApiError(404, "http_404"))).toBe(
      "Bu ID ile öğrenci bulunamadı ya da hesabın öğrenci rolü yok.",
    );
    expect(enrollErrorText(new ApiError(409, "http_409"))).toBe("Bu öğrenci derse zaten kayıtlı.");
  });

  it("names a duplicate course and otherwise uses the shared message", () => {
    expect(createCourseErrorText(new ApiError(409, "http_409"))).toBe("Bu kod ve dönemle bir ders zaten var.");
    expect(createCourseErrorText(new ApiError(403, "http_403"))).toBe("Bu işlem için yetkin yok.");
  });
});
