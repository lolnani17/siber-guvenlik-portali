// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { StudentProgressDashboard, TeacherProgressDashboard } from "@/components/progress-dashboard";
import type { StudentProgress, TeacherProgress } from "@/lib/progress";

const api = vi.hoisted(() => ({ studentProgress: vi.fn(), teacherProgress: vi.fn() }));
const auth = vi.hoisted(() => ({ token: vi.fn(() => "access-token"), handleAuthError: vi.fn() }));
vi.mock("@/lib/progress", () => api);
vi.mock("@/lib/session", () => ({ useSession: () => auth }));

const emptyStats = { completed_attempts: 0, distinct_completed_quizzes: 0, scored_attempts: 0, total_questions_answered: 0, correct_answers: 0, incorrect_answers: 0, average_score_percent: null };
const emptyStudent: StudentProgress = {
  course_id: "course-1", completed_attempts: 0, distinct_completed_quizzes: 0,
  total_questions_answered: 0, correct_answers: 0, incorrect_answers: 0,
  topic_performance: [], chronological_score_history: { items: [], total: 0, limit: 30, offset: 0 },
  difficulty_breakdown: [], practice_quiz_statistics: emptyStats, official_quiz_statistics: emptyStats,
  repeated_attempt_information: [], recent_activity: [],
};
const emptyTeacher: TeacherProgress = {
  course_id: "course-1", enrolled_student_count: 0, students_with_completed_quizzes: 0,
  class_performance: {
    practice: { completed_attempts: 0, distinct_quiz_student_completions: 0, scored_attempts: 0, students_with_scores: 0, average_student_score_percent: null, total_questions_answered: 0, correct_answers: 0, incorrect_answers: 0 },
    official: { completed_attempts: 0, distinct_quiz_student_completions: 0, scored_attempts: 0, students_with_scores: 0, average_student_score_percent: null, total_questions_answered: 0, correct_answers: 0, incorrect_answers: 0 },
  },
  practice_topic_performance: [], official_topic_performance: [], students: { items: [], total: 0, limit: 20, offset: 0 },
};

describe("Progress dashboards", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("loads only the authenticated student's course progress and renders empty state", async () => {
    api.studentProgress.mockResolvedValue(emptyStudent);
    render(<StudentProgressDashboard courseId="course-1" />);
    expect(await screen.findByText("Henüz tamamlanmış quiz yok.")).toBeTruthy();
    expect(api.studentProgress).toHaveBeenCalledWith("access-token", "course-1", 30, 0);
    expect(screen.getByText(/resmî ders notu değildir/)).toBeTruthy();
  });

  it("renders topic samples, practice/official separation and pages score history", async () => {
    api.studentProgress.mockResolvedValue({
      ...emptyStudent,
      completed_attempts: 2, distinct_completed_quizzes: 1, correct_answers: 8, incorrect_answers: 2,
      topic_performance: [
        { topic: "SQL", questions_answered: 10, correct_answers: 8, incorrect_answers: 2, success_percent: 80 },
        { topic: "Kimlik doğrulama", questions_answered: 4, correct_answers: 2, incorrect_answers: 2, success_percent: 50 },
      ],
      practice_quiz_statistics: { ...emptyStats, completed_attempts: 2, scored_attempts: 2, average_score_percent: 80 },
      chronological_score_history: { items: [{ attempt_id: "attempt-1", quiz_id: "quiz-1", quiz_title: "SQL practice", mode: "practice", started_at: "2026-12-05T10:00:00Z", submitted_at: "2026-12-05T10:05:00Z", score_points: 4, max_points: 5, score_percent: 80 }], total: 35, limit: 30, offset: 0 },
    } satisfies StudentProgress);
    const user = userEvent.setup();
    render(<StudentProgressDashboard courseId="course-1" />);
    expect(await screen.findByText("SQL")).toBeTruthy();
    expect(screen.getByText("Kimlik doğrulama")).toBeTruthy();
    expect(screen.getByRole("img", { name: "Tamamlanan quizlerin kronolojik puan grafiği" })).toBeTruthy();
    expect(screen.getByText("Pratik ortalaması")).toBeTruthy();
    expect(screen.getByText("Resmî quiz ortalaması")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Sonraki" }));
    await waitFor(() => expect(api.studentProgress).toHaveBeenLastCalledWith("access-token", "course-1", 30, 30));
  });

  it("loads teacher course analytics and shows empty roster and null averages", async () => {
    api.teacherProgress.mockResolvedValue(emptyTeacher);
    render(<TeacherProgressDashboard courseId="course-1" />);
    expect(await screen.findByText("Bu derse henüz öğrenci kaydı yok.")).toBeTruthy();
    expect(api.teacherProgress).toHaveBeenCalledWith("access-token", "course-1", 20, 0);
    expect(screen.getAllByText("Veri yok").length).toBeGreaterThan(0);
  });

  it("renders teacher topics with sample counts and paginates only the roster", async () => {
    api.teacherProgress.mockResolvedValue({
      ...emptyTeacher,
      enrolled_student_count: 21, students_with_completed_quizzes: 1,
      practice_topic_performance: [{ topic: "SQL", answered_question_samples: 6, student_samples: 2, correct_answers: 3, incorrect_answers: 3, success_percent: 50 }],
      students: { items: [], total: 21, limit: 20, offset: 0 },
    } satisfies TeacherProgress);
    const user = userEvent.setup();
    render(<TeacherProgressDashboard courseId="course-1" />);
    expect(await screen.findByText(/6 yanıt · 2 öğrenci/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Sonraki öğrenci sayfası" }));
    await waitFor(() => expect(api.teacherProgress).toHaveBeenLastCalledWith("access-token", "course-1", 20, 20));
  });

  it.each([401, 403, 500])("shows HTTP %s through the shared auth/error behavior", async (status) => {
    api.studentProgress.mockRejectedValue(new ApiError(status, status === 401 ? "unauthorized" : status === 403 ? "http_403" : "http_500"));
    render(<StudentProgressDashboard courseId="course-1" />);
    const expected = status === 401 ? "Oturumun süresi doldu. Lütfen yeniden giriş yap." : status === 403 ? "Bu işlem için yetkin yok." : "Bir şeyler ters gitti. Biraz sonra tekrar dene.";
    expect(await screen.findByText(expected)).toBeTruthy();
    expect(auth.handleAuthError).toHaveBeenCalled();
  });

  it("shows loading while the teacher API is pending", () => {
    api.teacherProgress.mockReturnValue(new Promise(() => undefined));
    render(<TeacherProgressDashboard courseId="course-1" />);
    expect(screen.getByRole("status").textContent).toContain("yükleniyor");
  });
});
