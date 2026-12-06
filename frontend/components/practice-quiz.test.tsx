// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { PracticeQuizFlow } from "@/components/practice-quiz";
import type { PracticeQuiz, QuizAttempt } from "@/lib/quizzes";

const api = vi.hoisted(() => ({
  generatePracticeQuiz: vi.fn(),
  practiceQuizzes: vi.fn(),
  saveQuizAnswers: vi.fn(),
  startQuizAttempt: vi.fn(),
  submitQuizAttempt: vi.fn(),
}));
const auth = vi.hoisted(() => ({ token: vi.fn(() => "test-access-token"), handleAuthError: vi.fn() }));

vi.mock("@/lib/quizzes", () => api);
vi.mock("@/lib/session", () => ({
  useSession: () => auth,
}));

function makeQuiz(): PracticeQuiz {
  const questions = Array.from({ length: 5 }, (_, index) => ({
    id: `question-${index + 1}`,
    position: index + 1,
    prompt: `Question ${index + 1}`,
    topic: "SQL injection",
    difficulty: "medium" as const,
    options: ["a", "b", "c", "d"].map((id) => ({ id, text: `Option ${id.toUpperCase()}` })),
    sources: [{
      document_id: `document-${index + 1}`,
      chunk_id: `chunk-${index + 1}`,
      title: "Course SQL notes",
      section: null,
      page: index + 1,
    }],
  }));
  return {
    id: "quiz-1",
    course_id: "course-1",
    mode: "practice",
    status: "published",
    topic: "SQL injection",
    difficulty: "medium",
    question_count: 5,
    questions,
    created_at: "2026-12-06T12:00:00Z",
  };
}

function makeAttempt(quiz = makeQuiz()): QuizAttempt {
  const questions = quiz.questions.map(({ id, position, prompt, options, sources }) => ({
    id, position, prompt, options, sources,
  }));
  return {
    id: "attempt-1",
    quiz_id: quiz.id,
    mode: "practice",
    status: "in_progress",
    started_at: "2026-12-06T12:00:00Z",
    submitted_at: null,
    score_points: null,
    max_points: null,
    score_percent: null,
    questions,
    answers: [],
  };
}

function makeResult(quiz = makeQuiz()): QuizAttempt {
  return {
    ...makeAttempt(quiz),
    status: "submitted",
    submitted_at: "2026-12-06T12:01:00Z",
    score_points: 4,
    max_points: 5,
    score_percent: "80.00",
    answers: quiz.questions.map((question) => ({
      question_id: question.id,
      selected_option_id: "b",
      correct_option_id: "b",
      is_correct: true,
      explanation: "Parametreler girdiyi SQL yapısından ayırır.",
    })),
  };
}

async function generate(user: ReturnType<typeof userEvent.setup>, quiz = makeQuiz()) {
  api.generatePracticeQuiz.mockResolvedValueOnce(quiz);
  await user.type(screen.getByRole("textbox", { name: "Konu" }), "SQL injection");
  await user.click(screen.getByRole("button", { name: "Pratik quiz oluştur" }));
  await screen.findByRole("heading", { name: "SQL injection" });
}

describe("PracticeQuizFlow", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.practiceQuizzes.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 });
  });
  afterEach(() => {
    cleanup();
  });

  it("submits the selected topic, difficulty and supported question count", async () => {
    const user = userEvent.setup();
    api.generatePracticeQuiz.mockResolvedValueOnce(makeQuiz());
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.type(screen.getByRole("textbox", { name: "Konu" }), "SQL injection");
    await user.selectOptions(screen.getByRole("combobox", { name: "Zorluk" }), "hard");
    await user.selectOptions(screen.getByRole("combobox", { name: "Soru sayısı" }), "10");
    await user.click(screen.getByRole("button", { name: "Pratik quiz oluştur" }));
    await screen.findByText("Question 1");
    expect(api.generatePracticeQuiz).toHaveBeenCalledWith(
      "test-access-token",
      "course-1",
      expect.objectContaining({ topic: "SQL injection", difficulty: "hard", question_count: 10 }),
    );
    expect(api.generatePracticeQuiz.mock.calls[0]![2].client_request_id).toMatch(/^[0-9a-f-]{36}$/i);
  });

  it("renders generated questions, four options and real citation metadata without answer keys", async () => {
    const user = userEvent.setup();
    render(<PracticeQuizFlow courseId="course-1" />);
    await generate(user);
    expect(screen.getByText("Question 1")).toBeTruthy();
    expect(screen.getAllByText("Option A")).toHaveLength(5);
    expect(screen.getAllByText("Option D")).toHaveLength(5);
    expect(screen.getAllByText(/Kaynak: Course SQL notes, s\./)).toHaveLength(5);
    expect(screen.queryByText(/Doğru seçenek:/)).toBeNull();
    expect(screen.queryByText("Parametreler girdiyi SQL yapısından ayırır.")).toBeNull();
  });

  it("starts an M1 attempt, saves selected answers, submits once and displays only graded result fields", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const attempt = makeAttempt(quiz);
    const result = makeResult(quiz);
    api.startQuizAttempt.mockResolvedValueOnce(attempt);
    api.saveQuizAnswers.mockResolvedValueOnce(attempt);
    api.submitQuizAttempt.mockResolvedValueOnce(result);
    render(<PracticeQuizFlow courseId="course-1" />);
    await generate(user, quiz);
    await user.click(screen.getByRole("button", { name: "Quize başla" }));
    await screen.findByRole("heading", { name: "Cevaplarını seç" });
    for (let index = 1; index <= 5; index++) {
      await user.click(screen.getByRole("radio", { name: `Soru ${index}, B: Option B` }));
    }
    await user.click(screen.getByRole("button", { name: "Yanıtları gönder ve puanla" }));
    await screen.findByRole("heading", { name: "Sonucun" });
    expect(api.startQuizAttempt).toHaveBeenCalledWith("test-access-token", "quiz-1", expect.any(String));
    expect(api.saveQuizAnswers).toHaveBeenCalledWith("test-access-token", "attempt-1", [
      { question_id: "question-1", selected_option_id: "b" },
      { question_id: "question-2", selected_option_id: "b" },
      { question_id: "question-3", selected_option_id: "b" },
      { question_id: "question-4", selected_option_id: "b" },
      { question_id: "question-5", selected_option_id: "b" },
    ]);
    expect(api.submitQuizAttempt).toHaveBeenCalledWith("test-access-token", "attempt-1", expect.any(String));
    expect(screen.getByText("4 / 5")).toBeTruthy();
    expect(screen.getAllByText("Doğru seçenek: Option B")).toHaveLength(5);
    expect(screen.getAllByText("Parametreler girdiyi SQL yapısından ayırır.")).toHaveLength(5);
  });

  it("loads previous quizzes from the course-scoped API and opens one without mock data", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    api.practiceQuizzes.mockResolvedValue({ items: [quiz], total: 1, limit: 20, offset: 0 });
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Quizi aç" }));
    await waitFor(() => expect(screen.getByText("Question 1")).toBeTruthy());
    expect(api.practiceQuizzes).toHaveBeenCalledWith("test-access-token", "course-1");
  });

  it("forwards 401 to session auth handling and shows no fabricated result", async () => {
    const user = userEvent.setup();
    api.generatePracticeQuiz.mockRejectedValueOnce(new ApiError(401, "unauthorized"));
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.type(screen.getByRole("textbox", { name: "Konu" }), "SQL injection");
    await user.click(screen.getByRole("button", { name: "Pratik quiz oluştur" }));
    await screen.findByText("Oturumun süresi doldu. Lütfen yeniden giriş yap.");
    expect(auth.handleAuthError).toHaveBeenCalledWith(expect.objectContaining({ status: 401 }));
    expect(screen.queryByText("Sonucun")).toBeNull();
  });

  it("shows loading and terminal provider errors without offering an unsafe retry", async () => {
    const user = userEvent.setup();
    let rejectGeneration!: (error: Error) => void;
    api.generatePracticeQuiz.mockReturnValueOnce(new Promise((_resolve, reject) => { rejectGeneration = reject; }));
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.type(screen.getByRole("textbox", { name: "Konu" }), "SQL injection");
    await user.click(screen.getByRole("button", { name: "Pratik quiz oluştur" }));
    expect(await screen.findByText("Ders kaynakları aranıyor ve sorular hazırlanıyor.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Quiz hazırlanıyor…" })).toHaveProperty("disabled", true);
    rejectGeneration(new ApiError(503, "provider_unavailable", null, null, false));
    await screen.findByText("Yapay zeka servisi şu an kullanılamıyor.");
    expect(screen.queryByRole("button", { name: /aynı isteği tekrar dene/i })).toBeNull();
  });

  it("allows only an explicit same-ID retry for retryable provider responses", async () => {
    const user = userEvent.setup();
    api.generatePracticeQuiz
      .mockRejectedValueOnce(new ApiError(503, "provider_rate_limited", null, null, true))
      .mockResolvedValueOnce(makeQuiz());
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.type(screen.getByRole("textbox", { name: "Konu" }), "SQL injection");
    await user.click(screen.getByRole("button", { name: "Pratik quiz oluştur" }));
    await screen.findByText("Yapay zeka servisi yoğun. Bekleme süresi dolunca aynı isteği deneyebilirsin.");
    expect(api.generatePracticeQuiz).toHaveBeenCalledTimes(1);
    const retry = screen.getByRole("button", { name: "Aynı isteği tekrar dene" });
    await user.click(retry);
    await screen.findByText("Question 1");
    expect(api.generatePracticeQuiz).toHaveBeenCalledTimes(2);
    expect(api.generatePracticeQuiz.mock.calls[0]![2].client_request_id).toBe(
      api.generatePracticeQuiz.mock.calls[1]![2].client_request_id,
    );
  });
});
