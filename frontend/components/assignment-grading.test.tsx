// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { AssignmentGrading } from "@/components/assignment-grading";
import type { Assignment, Roster, RosterItem, TeacherSubmission } from "@/lib/assignments";

const api = vi.hoisted(() => ({ getAssignment: vi.fn(), listSubmissions: vi.fn(), saveGrade: vi.fn(), approveGrade: vi.fn() }));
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
};

async function renderLoaded() {
  api.getAssignment.mockResolvedValue(assignment);
  api.listSubmissions.mockResolvedValue(roster);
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
