// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { TeacherAssignments } from "@/components/teacher-assignments";
import type { Assignment } from "@/lib/assignments";

const api = vi.hoisted(() => ({ listAssignments: vi.fn(), createAssignment: vi.fn(), updateAssignment: vi.fn(), publishAssignment: vi.fn() }));
const auth = vi.hoisted(() => ({ token: vi.fn(() => "access-token"), handleAuthError: vi.fn() }));
vi.mock("@/lib/assignments", async (importOriginal) => ({ ...(await importOriginal<object>()), ...api }));
vi.mock("@/lib/session", () => ({ useSession: () => auth }));
vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));

const draft: Assignment = {
  id: "a-1", course_id: "course-1", title: "SQL raporu", instructions: "Yaz.", due_at: null, status: "draft",
  rubric: [{ criterion_id: "analiz", description: "Analiz", max_points: 10 }], max_points: 10,
  published_at: null, created_at: "2026-12-01T09:00:00Z", updated_at: "2026-12-01T09:00:00Z",
  counts: { students: 12, submitted: 0, pending_approval: 0, approved: 0 }, submission_status: null,
};

describe("TeacherAssignments", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("lists assignments with status and counts", async () => {
    api.listAssignments.mockResolvedValue({
      items: [draft, { ...draft, id: "a-2", title: "XSS", status: "published", counts: { students: 12, submitted: 7, pending_approval: 2, approved: 3 } }],
      total: 2,
    });
    render(<TeacherAssignments courseId="course-1" />);
    expect(await screen.findByText("SQL raporu")).toBeTruthy();
    expect(screen.getByText("Taslak")).toBeTruthy();
    expect(screen.getByText("Yayında")).toBeTruthy();
    expect(screen.getByText("7/12 teslim, 2 onay bekliyor, 3 onaylandı")).toBeTruthy();
  });

  it("creates a draft with a rubric built from rows and shows the total", async () => {
    api.listAssignments.mockResolvedValue({ items: [], total: 0 });
    api.createAssignment.mockResolvedValue({ ...draft, id: "a-9", title: "Yeni ödev" });
    const user = userEvent.setup();
    render(<TeacherAssignments courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Yeni ödev" }));
    await user.type(screen.getByLabelText("Başlık"), "Yeni ödev");
    await user.type(screen.getByLabelText("Yönerge"), "Açıkla.");
    await user.type(screen.getByLabelText("Kriter 1 açıklaması"), "Girdi doğrulaması");
    await user.click(screen.getByRole("button", { name: "+ Kriter ekle" }));
    await user.type(screen.getByLabelText("Kriter 2 açıklaması"), "Rapor");
    await user.clear(screen.getByLabelText("Kriter 2 azami puanı"));
    await user.type(screen.getByLabelText("Kriter 2 azami puanı"), "150");
    expect(screen.getByText("Puan 1 ile 100 arasında bir tam sayı olmalı.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Taslak olarak oluştur" }) as HTMLButtonElement).disabled).toBe(true);
    await user.clear(screen.getByLabelText("Kriter 2 azami puanı"));
    await user.type(screen.getByLabelText("Kriter 2 azami puanı"), "15");
    expect(screen.getByText("25 puan")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Taslak olarak oluştur" }));
    expect(api.createAssignment).toHaveBeenCalledWith("access-token", "course-1", {
      title: "Yeni ödev",
      instructions: "Açıkla.",
      due_at: null,
      rubric: [
        { criterion_id: "girdi-dogrulamasi", description: "Girdi doğrulaması", max_points: 10 },
        { criterion_id: "rapor", description: "Rapor", max_points: 15 },
      ],
    });
    expect(await screen.findByRole("link", { name: "Yeni ödev" })).toBeTruthy();
  });

  it("publishes a draft only after confirmation", async () => {
    api.listAssignments.mockResolvedValue({ items: [draft], total: 1 });
    api.publishAssignment.mockResolvedValue({ ...draft, status: "published" });
    const user = userEvent.setup();
    render(<TeacherAssignments courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Yayımla" }));
    expect(screen.getByText(/Yayımlandıktan sonra öğrenciler görür; rubrik ilk teslimden sonra değiştirilemez/)).toBeTruthy();
    expect(api.publishAssignment).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Evet, yayımla" }));
    expect(api.publishAssignment).toHaveBeenCalledWith("access-token", "course-1", "a-1");
    expect(await screen.findByText("Yayında")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Düzenle" })).toBeNull();
  });

  it("maps assignment_not_draft when saving an edit", async () => {
    api.listAssignments.mockResolvedValue({ items: [draft], total: 1 });
    api.updateAssignment.mockRejectedValue(new ApiError(409, "assignment_not_draft"));
    const user = userEvent.setup();
    render(<TeacherAssignments courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Düzenle" }));
    await user.type(screen.getByLabelText("Başlık"), " 2");
    await user.click(screen.getByRole("button", { name: "Değişiklikleri kaydet" }));
    expect(await screen.findByText("Yayımlanmış ödev düzenlenemez.")).toBeTruthy();
    expect(api.updateAssignment.mock.calls[0]![3]).toMatchObject({ title: "SQL raporu 2", rubric: [{ criterion_id: "analiz", description: "Analiz", max_points: 10 }] });
  });
});
