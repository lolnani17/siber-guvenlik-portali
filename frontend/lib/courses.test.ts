import { describe, expect, it } from "vitest";
import { describeError, errorText, ApiError } from "@/lib/api";
import { formatDay, homePathFor, isUuid } from "@/lib/courses";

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
    expect(errorText("tutor_rate_limited")).toBe("Çok sık soru gönderdin. Biraz bekleyip tekrar dene.");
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
