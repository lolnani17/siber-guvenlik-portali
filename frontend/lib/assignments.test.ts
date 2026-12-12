import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import {
  aiSuggestionErrorText,
  approveGrade,
  assignCriterionIds,
  assignmentErrorText,
  createAssignment,
  getAiGradeSuggestion,
  getAssignment,
  getMySubmission,
  isoToLocalInput,
  listAssignments,
  listSubmissions,
  localInputToIso,
  parsePoints,
  publishAssignment,
  requestAiGradeSuggestion,
  rubricTotal,
  saveGrade,
  slugify,
  submitMySubmission,
  updateAssignment,
} from "@/lib/assignments";

afterEach(() => vi.unstubAllGlobals());

type FetchCall = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
const ok = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const problem = (status: number, code: string) =>
  new Response(JSON.stringify({ code }), { status, headers: { "Content-Type": "application/problem+json" } });

const rubric = [{ criterion_id: "analiz", description: "Analiz", max_points: 10 }];

describe("M3 assignments API client", () => {
  it("uses the documented endpoints, methods and bodies", async () => {
    const fetchMock = vi.fn<FetchCall>(async () => ok({ id: "ok" }));
    vi.stubGlobal("fetch", fetchMock);
    const input = { title: "Ödev", instructions: "Yaz", due_at: null, rubric };
    await listAssignments("token", "course/1");
    await getAssignment("token", "course-1", "a/1");
    await createAssignment("token", "course-1", input);
    await updateAssignment("token", "course-1", "a-1", { title: "Yeni" });
    await publishAssignment("token", "course-1", "a-1");
    await submitMySubmission("token", "a-1", "req-1", "metin");
    await getMySubmission("token", "a-1");
    await listSubmissions("token", "course-1", "a-1");
    await saveGrade("token", "s-1", { criteria: [{ criterion_id: "analiz", points: 7, feedback: null }], overall_feedback: "İyi" });
    await approveGrade("token", "s-1");
    expect(fetchMock.mock.calls.map((call) => [call[0], call[1]?.method ?? "GET"])).toEqual([
      ["/api/v1/courses/course%2F1/assignments", "GET"],
      ["/api/v1/courses/course-1/assignments/a%2F1", "GET"],
      ["/api/v1/courses/course-1/assignments", "POST"],
      ["/api/v1/courses/course-1/assignments/a-1", "PATCH"],
      ["/api/v1/courses/course-1/assignments/a-1/publish", "POST"],
      ["/api/v1/assignments/a-1/submissions/me", "PUT"],
      ["/api/v1/assignments/a-1/submissions/me", "GET"],
      ["/api/v1/courses/course-1/assignments/a-1/submissions", "GET"],
      ["/api/v1/assignment-submissions/s-1/grade", "PUT"],
      ["/api/v1/assignment-submissions/s-1/grade/approve", "POST"],
    ]);
    const body = (i: number) => JSON.parse(String(fetchMock.mock.calls[i]![1]?.body));
    expect(body(2)).toEqual(input);
    expect(body(3)).toEqual({ title: "Yeni" });
    expect(body(5)).toEqual({ client_request_id: "req-1", text: "metin" });
    expect(body(8)).toEqual({ criteria: [{ criterion_id: "analiz", points: 7, feedback: null }], overall_feedback: "İyi" });
    expect(fetchMock.mock.calls[0]![1]?.headers).toMatchObject({ Authorization: "Bearer token" });
  });

  it.each([200, 201])("accepts %s for a submission without retrying", async (status) => {
    const fetchMock = vi.fn<FetchCall>(async () => ok({ id: "sub-1" }, status));
    vi.stubGlobal("fetch", fetchMock);
    await expect(submitMySubmission("token", "a-1", "req-1", "metin")).resolves.toMatchObject({ id: "sub-1" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("treats a missing own submission (404) as not submitted", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => problem(404, "submission_not_found")));
    await expect(getMySubmission("token", "a-1")).resolves.toBeNull();
  });

  it("does not hide other errors when loading the own submission", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => problem(403, "forbidden")));
    await expect(getMySubmission("token", "a-1")).rejects.toMatchObject({ status: 403, code: "forbidden" });
  });

  it("keeps problem+json codes for conflicts", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => problem(409, "deadline_passed")));
    await expect(submitMySubmission("token", "a-1", "req-1", "x")).rejects.toMatchObject({ status: 409, code: "deadline_passed" });
  });
});

describe("AI grade suggestion client", () => {
  const suggestion = {
    id: "ai-1", submission_id: "s/1", state: "suggested", criteria: [], total_points: 0, overall_rationale: null,
    error_code: null, model: "m", prompt_version: "v1", created_at: "2026-12-06T10:00:00Z", stale: false, label: "Öneri",
  };

  it("loads the latest suggestion and requests a new one without a body", async () => {
    const fetchMock = vi.fn<FetchCall>(async () => ok(suggestion, 201));
    vi.stubGlobal("fetch", fetchMock);
    await expect(getAiGradeSuggestion("token", "s/1")).resolves.toMatchObject({ id: "ai-1" });
    await expect(requestAiGradeSuggestion("token", "s/1")).resolves.toMatchObject({ id: "ai-1", state: "suggested" });
    expect(fetchMock.mock.calls.map((call) => [call[0], call[1]?.method ?? "GET", call[1]?.body])).toEqual([
      ["/api/v1/assignment-submissions/s%2F1/ai-grade-suggestion", "GET", undefined],
      ["/api/v1/assignment-submissions/s%2F1/ai-grade-suggestion", "POST", undefined],
    ]);
    expect(fetchMock.mock.calls[1]![1]?.headers).toMatchObject({ Authorization: "Bearer token" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("treats a missing suggestion (404) as none yet", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => problem(404, "resource_not_found")));
    await expect(getAiGradeSuggestion("token", "s-1")).resolves.toBeNull();
  });

  it("does not hide other errors when loading a suggestion", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => problem(403, "insufficient_role")));
    await expect(getAiGradeSuggestion("token", "s-1")).rejects.toMatchObject({ status: 403 });
  });

  it("keeps the code and Retry-After of a rate-limited request", async () => {
    const fetchMock = vi.fn<FetchCall>(
      async () => new Response(JSON.stringify({ code: "rate_limited" }), { status: 429, headers: { "Retry-After": "30" } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await expect(requestAiGradeSuggestion("token", "s-1")).rejects.toMatchObject({ status: 429, code: "rate_limited", retryAfter: 30 });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["ai_suggestions_disabled", 409, "AI önerisi bu sunucuda kapalı."],
    ["grade_finalized", 409, "Not onaylandı; öneri artık gerekmiyor."],
    ["rate_limited", 429, "Çok sık istendi; biraz sonra tekrar deneyin."],
    ["provider_rate_limited", 503, "AI sağlayıcısı şu an yoğun; biraz sonra tekrar deneyin."],
    ["provider_timeout", 504, "Öneri zamanında tamamlanamadı."],
    ["provider_outcome_unknown", 502, "Öneri zamanında tamamlanamadı."],
    ["invalid_suggestion", 502, "AI'nın önerisi rubriğe uymadı; tekrar deneyebilirsiniz."],
    ["provider_unavailable", 503, "AI sağlayıcısına ulaşılamadı."],
    ["insufficient_role", 403, "Bu işlem için yetkin yok."],
    ["network_error", 0, "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene."],
  ])("maps %s", (code, status, text) => {
    expect(aiSuggestionErrorText(new ApiError(status, code))).toBe(text);
  });
});

describe("assignment error messages", () => {
  it.each([
    ["deadline_passed", 409, "Son teslim tarihi geçti."],
    ["submission_locked", 409, "Hocan puanlamaya başladığı için teslim artık değiştirilemez."],
    ["assignment_not_draft", 409, "Yayımlanmış ödev düzenlenemez."],
    ["rubric_locked", 409, "İlk teslimden sonra rubrik değiştirilemez."],
    ["grade_finalized", 409, "Not onaylandı, artık değiştirilemez."],
    ["grade_missing", 409, "Önce taslak puanı kaydedin."],
    ["validation_error", 422, "Gönderilen bilgi geçersiz. Alanları kontrol edip tekrar dene."],
    ["unauthorized", 401, "Oturumun süresi doldu. Lütfen yeniden giriş yap."],
    ["forbidden", 403, "Bu işlem için yetkin yok."],
    ["http_404", 404, "Ödev bulunamadı ya da bu derse erişimin yok."],
    ["network_error", 0, "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene."],
    ["http_500", 500, "Bir şeyler ters gitti. Biraz sonra tekrar dene."],
  ])("maps %s", (code, status, text) => {
    expect(assignmentErrorText(new ApiError(status, code))).toBe(text);
  });

  it("shows a generic error for a reused idempotency key", () => {
    expect(assignmentErrorText(new ApiError(409, "idempotency_key_reused"))).toBe("Teslim kaydedilemedi. Lütfen tekrar dene.");
  });
});

describe("assignment helpers", () => {
  it("derives unique criterion ids from descriptions with a kriter-N fallback", () => {
    expect(slugify("Girdi doğrulaması ÇŞİ")).toBe("girdi-dogrulamasi-csi");
    expect(assignCriterionIds([
      { criterion_id: "", description: "Analiz" },
      { criterion_id: "", description: "Analiz" },
      { criterion_id: "", description: "???" },
      { criterion_id: "mevcut_id", description: "Başka" },
    ])).toEqual(["analiz", "analiz-2", "kriter-3", "mevcut_id"]);
  });

  it("sums rubric points", () => {
    expect(rubricTotal([{ max_points: 10 }, { max_points: 25 }])).toBe(35);
  });

  it("parses integer points in range only", () => {
    expect(parsePoints("7", 10)).toBe(7);
    expect(parsePoints("0", 10)).toBe(0);
    expect(parsePoints("11", 10)).toBeNull();
    expect(parsePoints("-1", 10)).toBeNull();
    expect(parsePoints("2.5", 10)).toBeNull();
    expect(parsePoints("", 10)).toBeNull();
  });

  it("converts datetime-local values to timezone-aware ISO and back", () => {
    const iso = localInputToIso("2026-12-10T23:59");
    expect(iso).toMatch(/^2026-12-10T23:59:00[+-]\d{2}:\d{2}$/);
    expect(new Date(iso!).getTime()).toBe(new Date("2026-12-10T23:59").getTime());
    expect(isoToLocalInput(iso)).toBe("2026-12-10T23:59");
    expect(localInputToIso("")).toBeNull();
    expect(isoToLocalInput(null)).toBe("");
  });
});
