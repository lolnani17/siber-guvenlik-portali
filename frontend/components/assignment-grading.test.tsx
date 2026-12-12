// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { AssignmentGrading } from "@/components/assignment-grading";
import type { AiGradeSuggestion, Assignment, Roster, RosterItem, TeacherSubmission } from "@/lib/assignments";

const api = vi.hoisted(() => ({
  getAssignment: vi.fn(),
  listSubmissions: vi.fn(),
  saveGrade: vi.fn(),
  approveGrade: vi.fn(),
  getAiGradeSuggestion: vi.fn(),
  requestAiGradeSuggestion: vi.fn(),
}));
const auth = vi.hoisted(() => ({ token: vi.fn(() => "access-token"), handleAuthError: vi.fn() }));
vi.mock("@/lib/assignments", async (importOriginal) => ({ ...(await importOriginal<object>()), ...api }));
vi.mock("@/lib/session", () => ({ useSession: () => auth }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));

const assignment: Assignment = {
  id: "a-1", course_id: "course-1", title: "SQL injection analizi", instructions: "Analiz et.",
  due_at: "2026-12-20T20:59:00Z", status: "published",
  rubric: [
    { criterion_id: "analiz", description: "Analiz", max_points: 10 },
    { criterion_id: "cozum", description: "Çözüm", max_points: 5 },
  ],
  max_points: 15, published_at: "2026-12-01T10:00:00Z", created_at: "2026-12-01T09:00:00Z", updated_at: "2026-12-01T10:00:00Z",
  counts: { students: 3, submitted: 2, pending_approval: 0, approved: 0 }, submission_status: null,
};
const submission: TeacherSubmission = {
  id: "sub-1", assignment_id: "a-1", text: "Satır 1\n    girintili satır", submitted_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z", status: "submitted", grade: null,
};
const grade = (approved_at: string | null) => ({
  criteria: [
    { criterion_id: "analiz", points: 8, max_points: 10, feedback: "İyi" },
    { criterion_id: "cozum", points: 4, max_points: 5, feedback: null },
  ],
  overall_feedback: "Genel olarak iyi.", total_points: 12, max_points: 15, graded_at: "2026-12-06T10:00:00Z", approved_at,
});
const ayse: RosterItem = { student: { user_id: "u-1", display_name: "Ayşe Yılmaz" }, submission };
const roster: Roster = {
  items: [
    ayse,
    { student: { user_id: "u-2", display_name: "Mehmet Kaya" }, submission: null },
    { student: { user_id: "u-3", display_name: "Zeynep Demir" }, submission: { ...submission, id: "sub-3", status: "approved", grade: grade("2026-12-06T11:00:00Z") } },
  ],
  total: 3,
  ai_suggestions_enabled: false,
};

async function renderLoaded(list: Roster = roster) {
  api.getAssignment.mockResolvedValue(assignment);
  api.listSubmissions.mockResolvedValue(list);
  render(<AssignmentGrading courseId="course-1" assignmentId="a-1" />);
  await screen.findByText("SQL injection analizi");
}

describe("AssignmentGrading", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("renders the full roster with status chips and the selected submission text", async () => {
    await renderLoaded();
    expect(api.listSubmissions).toHaveBeenCalledWith("access-token", "course-1", "a-1");
    const list = within(screen.getByRole("region", { name: "Öğrenci listesi" }));
    expect(list.getByRole("button", { name: /Ayşe Yılmaz\s*Teslim etti/ })).toBeTruthy();
    expect(list.getByRole("button", { name: /Mehmet Kaya\s*Teslim etmedi/ })).toBeTruthy();
    expect(list.getByRole("button", { name: /Zeynep Demir\s*Onaylandı/ })).toBeTruthy();
    expect(screen.getByLabelText("Teslim metni").textContent).toBe("Satır 1\n    girintili satır");
    expect(screen.getAllByText(/siz onaylayana kadar/).length).toBeGreaterThan(0);
  });

  it("shows 'Teslim yok' and no form for a student who did not submit", async () => {
    const user = userEvent.setup();
    await renderLoaded();
    await user.click(screen.getByRole("button", { name: /Mehmet Kaya/ }));
    expect(screen.getByText("Teslim yok")).toBeTruthy();
    expect(screen.queryByRole("form", { name: "Rubrik puanlama" })).toBeNull();
  });

  it("computes the live total and blocks points out of range", async () => {
    const user = userEvent.setup();
    await renderLoaded();
    const save = screen.getByRole("button", { name: "Taslak puanı kaydet" }) as HTMLButtonElement;
    await user.type(screen.getByLabelText("Analiz puanı"), "8");
    expect(screen.getByTestId("grade-total").textContent).toBe("8 / 15");
    await user.type(screen.getByLabelText("Çözüm puanı"), "7");
    expect(screen.getByText("0 ile 5 arasında bir tam sayı girin.")).toBeTruthy();
    expect(save.disabled).toBe(true);
    await user.clear(screen.getByLabelText("Çözüm puanı"));
    await user.type(screen.getByLabelText("Çözüm puanı"), "4");
    expect(screen.getByTestId("grade-total").textContent).toBe("12 / 15");
    expect(save.disabled).toBe(false);
  });

  it("saves a draft grade, then approves it after confirmation and becomes read-only", async () => {
    const user = userEvent.setup();
    await renderLoaded();
    api.saveGrade.mockResolvedValue({ ...ayse, submission: { ...submission, status: "pending_approval", grade: grade(null) } });
    api.approveGrade.mockResolvedValue({ ...ayse, submission: { ...submission, status: "approved", grade: grade("2026-12-06T12:00:00Z") } });

    const approveButton = () => screen.getByRole("button", { name: "Notu onayla ve öğrenciye göster" }) as HTMLButtonElement;
    expect(approveButton().disabled).toBe(true);
    await user.type(screen.getByLabelText("Analiz puanı"), "8");
    await user.type(screen.getByLabelText("Analiz geri bildirimi"), "İyi");
    await user.type(screen.getByLabelText("Çözüm puanı"), "4");
    await user.type(screen.getByLabelText("Genel geri bildirim (isteğe bağlı)"), "Genel olarak iyi.");
    await user.click(screen.getByRole("button", { name: "Taslak puanı kaydet" }));

    expect(api.saveGrade).toHaveBeenCalledWith("access-token", "sub-1", {
      criteria: [
        { criterion_id: "analiz", points: 8, feedback: "İyi" },
        { criterion_id: "cozum", points: 4, feedback: null },
      ],
      overall_feedback: "Genel olarak iyi.",
    });
    expect(await screen.findByText(/Taslak puan kaydedildi/)).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Öğrenci listesi" })).getByRole("button", { name: /Ayşe Yılmaz\s*Onay bekliyor/ })).toBeTruthy();

    await user.click(approveButton());
    expect(api.approveGrade).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Evet, onayla" }));
    expect(api.approveGrade).toHaveBeenCalledWith("access-token", "sub-1");

    expect(await screen.findByText(/Onaylandı · .*artık değiştirilemez/)).toBeTruthy();
    expect((screen.getByLabelText("Analiz puanı") as HTMLInputElement).disabled).toBe(true);
    expect(screen.queryByRole("button", { name: "Taslak puanı kaydet" })).toBeNull();
  });

  it("shows an approved grade read-only with the approval date", async () => {
    const user = userEvent.setup();
    await renderLoaded();
    await user.click(screen.getByRole("button", { name: /Zeynep Demir/ }));
    expect(screen.getByText(/Onaylandı · /)).toBeTruthy();
    expect((screen.getByLabelText("Analiz puanı") as HTMLInputElement).value).toBe("8");
    expect((screen.getByLabelText("Analiz puanı") as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByTestId("grade-total").textContent).toBe("12 / 15");
    expect(screen.queryByRole("button", { name: "Notu onayla ve öğrenciye göster" })).toBeNull();
  });

  it("shows the Turkish message for grade_finalized", async () => {
    const user = userEvent.setup();
    await renderLoaded();
    api.saveGrade.mockRejectedValue(new ApiError(409, "grade_finalized"));
    await user.type(screen.getByLabelText("Analiz puanı"), "8");
    await user.type(screen.getByLabelText("Çözüm puanı"), "4");
    await user.click(screen.getByRole("button", { name: "Taslak puanı kaydet" }));
    expect(await screen.findByText("Not onaylandı, artık değiştirilemez.")).toBeTruthy();
  });

  it("shows load errors without any sample data", async () => {
    api.getAssignment.mockRejectedValue(new ApiError(403, "http_403"));
    api.listSubmissions.mockResolvedValue(roster);
    render(<AssignmentGrading courseId="course-1" assignmentId="a-1" />);
    expect(await screen.findByText("Bu işlem için yetkin yok.")).toBeTruthy();
    expect(screen.queryByText("Ayşe Yılmaz")).toBeNull();
    expect(auth.handleAuthError).toHaveBeenCalled();
  });
});

const LABEL = "Yapay zekâ önerisidir; not değildir. Öğretmen kontrol etmelidir.";
const suggestion = (overrides: Partial<AiGradeSuggestion> = {}): AiGradeSuggestion => ({
  id: "ai-1", submission_id: "sub-1", state: "suggested",
  criteria: [
    { criterion_id: "analiz", points: 7, max_points: 10, rationale: "Analiz gerekçesi" },
    { criterion_id: "cozum", points: 3, max_points: 5, rationale: "Çözüm gerekçesi" },
  ],
  total_points: 10, overall_rationale: "Genel gerekçe metni", error_code: null, model: "test-model",
  prompt_version: "grading-v1", created_at: "2026-12-06T10:00:00Z", stale: false, label: LABEL,
  ...overrides,
});
const aiRoster: Roster = {
  ...roster,
  items: [...roster.items, { student: { user_id: "u-4", display_name: "Ali Can" }, submission: { ...submission, id: "sub-4" } }],
  total: 4,
  ai_suggestions_enabled: true,
};
const panel = () => screen.queryByRole("region", { name: "Yapay zekâ önerisi" });
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("AssignmentGrading AI suggestion panel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getAiGradeSuggestion.mockResolvedValue(null);
  });
  afterEach(cleanup);

  it("is hidden when the server disables AI suggestions", async () => {
    await renderLoaded();
    expect(screen.getByRole("form", { name: "Rubrik puanlama" })).toBeTruthy();
    expect(panel()).toBeNull();
    expect(api.getAiGradeSuggestion).not.toHaveBeenCalled();
  });

  it("is hidden for a student without a submission and for an approved grade", async () => {
    const user = userEvent.setup();
    await renderLoaded(aiRoster);
    expect(panel()).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Mehmet Kaya/ }));
    expect(panel()).toBeNull();
    await user.click(screen.getByRole("button", { name: /Zeynep Demir/ }));
    expect(screen.getByText(/Onaylandı · /)).toBeTruthy();
    expect(panel()).toBeNull();
    expect(api.getAiGradeSuggestion).not.toHaveBeenCalledWith("access-token", "sub-3");
  });

  it("requests a suggestion and shows it apart from the form with the server label", async () => {
    const user = userEvent.setup();
    await renderLoaded(aiRoster);
    expect(api.getAiGradeSuggestion).toHaveBeenCalledWith("access-token", "sub-1");
    const pending = deferred<AiGradeSuggestion>();
    api.requestAiGradeSuggestion.mockReturnValue(pending.promise);
    const region = within(panel()!);
    const ask = await region.findByRole("button", { name: "AI önerisi iste" });
    await user.click(ask);
    expect(region.getByText("Öneri hazırlanıyor…")).toBeTruthy();
    expect((ask as HTMLButtonElement).disabled).toBe(true);
    await user.click(ask);
    expect(api.requestAiGradeSuggestion).toHaveBeenCalledTimes(1);
    expect(api.requestAiGradeSuggestion).toHaveBeenCalledWith("access-token", "sub-1");

    pending.resolve(suggestion());
    expect(await region.findByText(LABEL)).toBeTruthy();
    expect(region.getByRole("heading", { name: "Yapay zekâ önerisi" })).toBeTruthy();
    expect(region.getByTestId("ai-points-analiz").textContent).toBe("7 / 10");
    expect(region.getByText("Analiz gerekçesi")).toBeTruthy();
    expect(region.getAllByText(/Gerekçe:/).length).toBe(2);
    expect(region.getByTestId("ai-total").textContent).toBe("10 / 15");
    expect(region.getByText("Genel gerekçe metni")).toBeTruthy();
    expect(region.getByTestId("ai-meta").textContent).toMatch(/^test-model · /);
    expect(region.getByRole("button", { name: "Yeni öneri iste" })).toBeTruthy();
    // The rubric form is untouched and nothing is saved or approved.
    const form = within(screen.getByRole("form", { name: "Rubrik puanlama" }));
    expect(form.queryByText("Analiz gerekçesi")).toBeNull();
    expect((screen.getByLabelText("Analiz puanı") as HTMLInputElement).value).toBe("");
    expect(api.saveGrade).not.toHaveBeenCalled();
    expect(api.approveGrade).not.toHaveBeenCalled();
  });

  it("copies only the points into the form, unsaved until the teacher saves", async () => {
    const user = userEvent.setup();
    api.getAiGradeSuggestion.mockResolvedValue(suggestion());
    await renderLoaded(aiRoster);
    await user.type(screen.getByLabelText("Analiz geri bildirimi"), "Benim notum");
    await user.click(await screen.findByRole("button", { name: "Puanları forma aktar" }));

    expect((screen.getByLabelText("Analiz puanı") as HTMLInputElement).value).toBe("7");
    expect((screen.getByLabelText("Çözüm puanı") as HTMLInputElement).value).toBe("3");
    expect(screen.getByTestId("grade-total").textContent).toBe("10 / 15");
    expect((screen.getByLabelText("Analiz geri bildirimi") as HTMLTextAreaElement).value).toBe("Benim notum");
    expect((screen.getByLabelText("Çözüm geri bildirimi") as HTMLTextAreaElement).value).toBe("");
    expect((screen.getByLabelText("Genel geri bildirim (isteğe bağlı)") as HTMLTextAreaElement).value).toBe("");
    expect(api.saveGrade).not.toHaveBeenCalled();
    expect(api.approveGrade).not.toHaveBeenCalled();
    expect((screen.getByRole("button", { name: "Notu onayla ve öğrenciye göster" }) as HTMLButtonElement).disabled).toBe(true);

    api.saveGrade.mockResolvedValue({ ...ayse, submission: { ...submission, status: "pending_approval", grade: grade(null) } });
    await user.click(screen.getByRole("button", { name: "Taslak puanı kaydet" }));
    expect(api.saveGrade).toHaveBeenCalledWith("access-token", "sub-1", {
      criteria: [
        { criterion_id: "analiz", points: 7, feedback: "Benim notum" },
        { criterion_id: "cozum", points: 3, feedback: null },
      ],
      overall_feedback: null,
    });
    expect(api.approveGrade).not.toHaveBeenCalled();
  });

  it("disables copying a stale suggestion", async () => {
    api.getAiGradeSuggestion.mockResolvedValue(suggestion({ stale: true }));
    await renderLoaded(aiRoster);
    expect(await screen.findByText("Öğrenci metni bu öneriden sonra değişti; yeni öneri isteyin.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Puanları forma aktar" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Yeni öneri iste" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("shows a stored failed suggestion with a retry button", async () => {
    const user = userEvent.setup();
    api.getAiGradeSuggestion.mockResolvedValue(
      suggestion({ state: "failed", criteria: null, total_points: null, overall_rationale: null, error_code: "provider_timeout" }),
    );
    api.requestAiGradeSuggestion.mockResolvedValue(suggestion({ id: "ai-2" }));
    await renderLoaded(aiRoster);
    expect(await screen.findByText("Son öneri başarısız oldu.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Puanları forma aktar" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Tekrar dene" }));
    expect(api.requestAiGradeSuggestion).toHaveBeenCalledWith("access-token", "sub-1");
    expect(await screen.findByRole("button", { name: "Puanları forma aktar" })).toBeTruthy();
  });

  it.each([
    [new ApiError(409, "ai_suggestions_disabled"), "AI önerisi bu sunucuda kapalı."],
    [new ApiError(409, "grade_finalized"), "Not onaylandı; öneri artık gerekmiyor."],
    [new ApiError(503, "provider_rate_limited"), "AI sağlayıcısı şu an yoğun; biraz sonra tekrar deneyin."],
    [new ApiError(504, "provider_timeout"), "Öneri zamanında tamamlanamadı."],
    [new ApiError(502, "provider_outcome_unknown"), "Öneri zamanında tamamlanamadı."],
    [new ApiError(502, "invalid_suggestion"), "AI'nın önerisi rubriğe uymadı; tekrar deneyebilirsiniz."],
    [new ApiError(503, "provider_unavailable"), "AI sağlayıcısına ulaşılamadı."],
  ])("shows the Turkish message for %s", async (error, text) => {
    const user = userEvent.setup();
    api.requestAiGradeSuggestion.mockRejectedValue(error);
    await renderLoaded(aiRoster);
    await user.click(await screen.findByRole("button", { name: "AI önerisi iste" }));
    expect(await within(panel()!).findByText(text)).toBeTruthy();
    expect(api.saveGrade).not.toHaveBeenCalled();
  });

  it("shows a countdown and blocks requests while rate limited", async () => {
    const user = userEvent.setup();
    api.requestAiGradeSuggestion.mockRejectedValue(new ApiError(429, "rate_limited", 30));
    await renderLoaded(aiRoster);
    const ask = await screen.findByRole("button", { name: "AI önerisi iste" });
    await user.click(ask);
    expect(await screen.findByText(/Çok sık istendi; biraz sonra tekrar deneyin\. \(30 sn sonra/)).toBeTruthy();
    expect((ask as HTMLButtonElement).disabled).toBe(true);
  });

  it("ignores a late suggestion for a previously selected student", async () => {
    const user = userEvent.setup();
    const ayseLoad = deferred<AiGradeSuggestion | null>();
    api.getAiGradeSuggestion.mockImplementation((_token: string, id: string) =>
      id === "sub-1" ? ayseLoad.promise : Promise.resolve(null),
    );
    await renderLoaded(aiRoster);
    await user.click(screen.getByRole("button", { name: /Ali Can/ }));
    expect(api.getAiGradeSuggestion).toHaveBeenCalledWith("access-token", "sub-4");
    ayseLoad.resolve(suggestion({ overall_rationale: "Ayşe'nin önerisi" }));

    const pending = deferred<AiGradeSuggestion>();
    api.requestAiGradeSuggestion.mockReturnValue(pending.promise);
    await user.click(await within(panel()!).findByRole("button", { name: "AI önerisi iste" }));
    await user.click(screen.getByRole("button", { name: /Ayşe Yılmaz/ }));
    expect(await screen.findByText("Ayşe'nin önerisi")).toBeTruthy();
    pending.resolve(suggestion({ submission_id: "sub-4", overall_rationale: "Ali'nin önerisi" }));
    await pending.promise;
    expect(screen.queryByText("Ali'nin önerisi")).toBeNull();
    await user.click(screen.getByRole("button", { name: /Ali Can/ }));
    expect(await screen.findByText("Bu teslim için henüz öneri istenmedi.")).toBeTruthy();

    expect(screen.queryByText("Ayşe'nin önerisi")).toBeNull();
    expect(screen.queryByText("Ali'nin önerisi")).toBeNull();
    expect(screen.queryByText(LABEL)).toBeNull();
  });
});
