// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { StudentAssignments } from "@/components/student-assignments";
import type { Assignment, StudentSubmission } from "@/lib/assignments";

const api = vi.hoisted(() => ({ listAssignments: vi.fn(), getMySubmission: vi.fn(), submitMySubmission: vi.fn() }));
const auth = vi.hoisted(() => ({ token: vi.fn(() => "access-token"), handleAuthError: vi.fn() }));
vi.mock("@/lib/assignments", async (importOriginal) => ({ ...(await importOriginal<object>()), ...api }));
vi.mock("@/lib/session", () => ({ useSession: () => auth }));

const future = new Date(Date.now() + 7 * 86_400_000).toISOString();
const past = new Date(Date.now() - 86_400_000).toISOString();
const base: Assignment = {
  id: "a-1", course_id: "course-1", title: "XSS raporu", instructions: "Bir XSS açığını anlat.",
  due_at: future, status: "published",
  rubric: [
    { criterion_id: "analiz", description: "Analiz", max_points: 10 },
    { criterion_id: "cozum", description: "Çözüm", max_points: 5 },
  ],
  max_points: 15, published_at: "2026-12-01T10:00:00Z", created_at: "2026-12-01T09:00:00Z", updated_at: "2026-12-01T10:00:00Z",
  counts: null, submission_status: "not_submitted",
};
const own = (text: string, extra: Partial<StudentSubmission> = {}): StudentSubmission => ({
  id: "sub-1", assignment_id: "a-1", text, submitted_at: "2026-12-05T10:00:00Z", updated_at: "2026-12-05T10:00:00Z",
  status: "submitted", grade: null, ...extra,
});

async function openAssignment(assignment: Assignment, submission: StudentSubmission | null) {
  api.listAssignments.mockResolvedValue({ items: [assignment], total: 1 });
  api.getMySubmission.mockResolvedValue(submission);
  const user = userEvent.setup();
  render(<StudentAssignments courseId="course-1" />);
  await user.click(await screen.findByRole("button", { name: new RegExp(assignment.title) }));
  await screen.findByRole("form", { name: "Ödev teslimi" });
  return user;
}

describe("StudentAssignments", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    let n = 0;
    vi.spyOn(crypto, "randomUUID").mockImplementation(() => `00000000-0000-4000-8000-00000000000${++n}` as `${string}-${string}-${string}-${string}-${string}`);
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("lists published assignments with due date and status", async () => {
    api.listAssignments.mockResolvedValue({
      items: [base, { ...base, id: "a-2", title: "Rapor 2", submission_status: "graded" }, { ...base, id: "a-3", title: "Taslak", status: "draft" }],
      total: 3,
    });
    render(<StudentAssignments courseId="course-1" />);
    expect(await screen.findByText("XSS raporu")).toBeTruthy();
    expect(screen.getByText("Teslim edilmedi")).toBeTruthy();
    expect(screen.getByText("Notlandı")).toBeTruthy();
    expect(screen.queryByText("Taslak")).toBeNull();
    expect(screen.getAllByText(/Son teslim:/).length).toBe(2);
  });

  it("submits with a fresh id, reuses it after a network error, and updates with a new id", async () => {
    const user = await openAssignment(base, null);
    expect(screen.getByText("Analiz")).toBeTruthy();
    expect(screen.getByText("0 / 20.000 karakter")).toBeTruthy();
    await user.type(screen.getByLabelText("Teslim metni"), "Cevabım");
    expect(screen.getByText("7 / 20.000 karakter")).toBeTruthy();

    api.submitMySubmission.mockRejectedValueOnce(new ApiError(0, "network_error"));
    await user.click(screen.getByRole("button", { name: "Teslim et" }));
    expect(await screen.findByText(/Sunucuya ulaşılamadı/)).toBeTruthy();

    api.submitMySubmission.mockResolvedValueOnce(own("Cevabım"));
    await user.click(screen.getByRole("button", { name: "Teslim et" }));
    expect(await screen.findByText("Teslimin kaydedildi.")).toBeTruthy();
    const firstId = "00000000-0000-4000-8000-000000000001";
    expect(api.submitMySubmission.mock.calls.map((c) => c.slice(1))).toEqual([
      ["a-1", firstId, "Cevabım"],
      ["a-1", firstId, "Cevabım"],
    ]);

    await user.type(screen.getByLabelText("Teslim metni"), " güncel");
    api.submitMySubmission.mockResolvedValueOnce(own("Cevabım güncel"));
    await user.click(screen.getByRole("button", { name: "Teslimi güncelle" }));
    expect(api.submitMySubmission).toHaveBeenLastCalledWith("access-token", "a-1", "00000000-0000-4000-8000-000000000002", "Cevabım güncel");
  });

  it("locks the textarea when the teacher already started grading", async () => {
    const user = await openAssignment(base, own("Eski"));
    await user.type(screen.getByLabelText("Teslim metni"), " yeni");
    api.submitMySubmission.mockRejectedValueOnce(new ApiError(409, "submission_locked"));
    await user.click(screen.getByRole("button", { name: "Teslimi güncelle" }));
    expect((await screen.findAllByText("Hocan puanlamaya başladığı için teslim artık değiştirilemez.")).length).toBeGreaterThan(0);
    expect((screen.getByLabelText("Teslim metni") as HTMLTextAreaElement).readOnly).toBe(true);
    expect(screen.queryByRole("button", { name: "Teslimi güncelle" })).toBeNull();
  });

  it("makes the submission read-only after the due date", async () => {
    await openAssignment({ ...base, due_at: past }, own("Teslim ettiğim metin"));
    const textarea = screen.getByLabelText("Teslim metni") as HTMLTextAreaElement;
    expect(textarea.readOnly).toBe(true);
    expect(textarea.value).toBe("Teslim ettiğim metin");
    expect(screen.getByText(/Son teslim tarihi geçti/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Teslim/ })).toBeNull();
  });

  it("shows the approved grade with per-criterion points and feedback", async () => {
    await openAssignment({ ...base, submission_status: "graded" }, own("Metin", {
      status: "graded",
      grade: {
        criteria: [
          { criterion_id: "analiz", points: 8, max_points: 10, feedback: "Kaynakları iyi kullanmışsın." },
          { criterion_id: "cozum", points: 3, max_points: 5, feedback: null },
        ],
        overall_feedback: "Güzel çalışma.", total_points: 11, max_points: 15,
        graded_at: "2026-12-06T10:00:00Z", approved_at: "2026-12-06T11:00:00Z",
      },
    }));
    const gradeSection = screen.getByRole("region", { name: "Notun" });
    expect(screen.getByTestId("student-grade-total").textContent).toBe("11 / 15");
    expect(gradeSection.textContent).toContain("8 / 10");
    expect(gradeSection.textContent).toContain("3 / 5");
    expect(screen.getByText("Kaynakları iyi kullanmışsın.")).toBeTruthy();
    expect(screen.getByText("Güzel çalışma.")).toBeTruthy();
    expect((screen.getByLabelText("Teslim metni") as HTMLTextAreaElement).readOnly).toBe(true);
  });

  it("shows list errors without falling back to sample data", async () => {
    api.listAssignments.mockRejectedValue(new ApiError(404, "http_404"));
    render(<StudentAssignments courseId="course-1" />);
    expect(await screen.findByText("Ödev bulunamadı ya da bu derse erişimin yok.")).toBeTruthy();
    expect(screen.queryByRole("listitem")).toBeNull();
  });
});
