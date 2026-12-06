// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { PracticeQuizFlow } from "@/components/practice-quiz";
import type { PracticeQuiz, QuizAttempt } from "@/lib/quizzes";

const api = vi.hoisted(() => ({
  generatePracticeQuiz: vi.fn(),
  getQuizAttempt: vi.fn(),
  practiceQuizAttempts: vi.fn(),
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
    api.practiceQuizAttempts.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 });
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

  it.each([{ points: 5, percent: "100.00", correct: 5 }, { points: 3, percent: "60.00", correct: 3 }])(
    "shows saved score and selected answers for $points/$correct results",
    async ({ points, percent, correct }) => {
      const user = userEvent.setup();
      const quiz = makeQuiz();
      const result = makeResult(quiz);
      result.score_points = points;
      result.score_percent = percent;
      result.answers = result.answers.map((answer, index) => ({
        ...answer,
        selected_option_id: index < correct ? "b" : "a",
        is_correct: index < correct,
      }));
      api.startQuizAttempt.mockResolvedValueOnce(makeAttempt(quiz));
      api.saveQuizAnswers.mockResolvedValueOnce(makeAttempt(quiz));
      api.submitQuizAttempt.mockResolvedValueOnce(result);
      render(<PracticeQuizFlow courseId="course-1" />);
      await generate(user, quiz);
      await user.click(screen.getByRole("button", { name: "Quize başla" }));
      for (let index = 1; index <= 5; index++) {
        await user.click(screen.getByRole("radio", { name: `Soru ${index}, ${index <= correct ? "B: Option B" : "A: Option A"}` }));
      }
      await user.click(screen.getByRole("button", { name: "Yanıtları gönder ve puanla" }));
      await screen.findByRole("heading", { name: "Sonucun" });
      expect(screen.getByText(`${points} / 5`)).toBeTruthy();
      expect(screen.getAllByText(/Seçtiğin yanıt:/)).toHaveLength(5);
      expect(screen.getAllByText("Doğru yanıt")).toHaveLength(correct);
      expect(screen.queryAllByText("Yanlış yanıt")).toHaveLength(5 - correct);
    },
  );

  it("opens the newest completed attempt from quiz history and lets the student revisit earlier attempts", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const older = { ...makeResult(quiz), id: "attempt-old", score_points: 3, score_percent: "60.00" };
    const newest = { ...makeResult(quiz), id: "attempt-new", score_points: 5, score_percent: "100.00" };
    api.practiceQuizzes.mockResolvedValue({ items: [quiz], total: 1, limit: 20, offset: 0 });
    api.practiceQuizAttempts.mockResolvedValueOnce({
      items: [
        { id: newest.id, quiz_id: quiz.id, status: "submitted", started_at: "2026-12-06T12:02:00Z", submitted_at: "2026-12-06T12:03:00Z", score_points: 5, max_points: 5, score_percent: "100.00" },
        { id: older.id, quiz_id: quiz.id, status: "submitted", started_at: "2026-12-06T12:00:00Z", submitted_at: "2026-12-06T12:01:00Z", score_points: 3, max_points: 5, score_percent: "60.00" },
      ], total: 2, limit: 20, offset: 0,
    });
    api.getQuizAttempt.mockResolvedValueOnce(newest).mockResolvedValueOnce(older);
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Quizi aç" }));
    await screen.findByRole("heading", { name: "Sonucun" });
    expect(screen.getByText("5 / 5")).toBeTruthy();
    await user.click(screen.getAllByRole("button", { name: "Sonucu aç" })[1]!);
    expect(await screen.findByText("3 / 5")).toBeTruthy();
    expect(api.practiceQuizzes).toHaveBeenCalledWith("test-access-token", "course-1");
    expect(api.practiceQuizAttempts).toHaveBeenCalledWith("test-access-token", "course-1", "quiz-1");
    expect(api.getQuizAttempt).toHaveBeenNthCalledWith(1, "test-access-token", "attempt-new");
  });

  it("resumes an open saved attempt and reveals answers only when the API permits them", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const open = makeAttempt(quiz);
    open.answers = [{ question_id: "question-1", selected_option_id: "c" }];
    api.practiceQuizzes.mockResolvedValue({ items: [quiz], total: 1, limit: 20, offset: 0 });
    api.practiceQuizAttempts.mockResolvedValue({ items: [{ id: open.id, quiz_id: quiz.id, status: "in_progress", started_at: open.started_at, submitted_at: null, score_points: null, max_points: null, score_percent: null }], total: 1, limit: 20, offset: 0 });
    api.getQuizAttempt.mockResolvedValue(open);
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Quizi aç" }));
    expect(await screen.findByRole("heading", { name: "Cevaplarını seç" })).toBeTruthy();
    expect(screen.getByRole("radio", { name: "Soru 1, C: Option C" })).toHaveProperty("checked", true);
    expect(screen.queryByText(/Doğru seçenek:/)).toBeNull();
    expect(screen.queryByText(/Açıklama/)).toBeNull();
  });

  it("recovers a committed submission after a network timeout without saving answers again", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const open = makeAttempt(quiz);
    const submitted = makeResult(quiz);
    api.startQuizAttempt.mockResolvedValueOnce(open);
    api.saveQuizAnswers.mockResolvedValueOnce(open);
    api.submitQuizAttempt.mockRejectedValueOnce(new ApiError(0, "network_error"));
    api.getQuizAttempt.mockResolvedValueOnce(submitted);
    render(<PracticeQuizFlow courseId="course-1" />);
    await generate(user, quiz);
    await user.click(screen.getByRole("button", { name: "Quize başla" }));
    for (let index = 1; index <= 5; index++) await user.click(screen.getByRole("radio", { name: `Soru ${index}, B: Option B` }));
    await user.click(screen.getByRole("button", { name: "Yanıtları gönder ve puanla" }));
    expect(await screen.findByRole("heading", { name: "Sonucun" })).toBeTruthy();
    expect(api.saveQuizAnswers).toHaveBeenCalledTimes(1);
    expect(api.submitQuizAttempt).toHaveBeenCalledTimes(1);
    expect(api.getQuizAttempt).toHaveBeenCalledWith("test-access-token", "attempt-1");
  });

  it("retains the same submission ID and confirms open attempt state before safe recovery", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const open = makeAttempt(quiz);
    open.answers = quiz.questions.map((question) => ({ question_id: question.id, selected_option_id: "b" }));
    const submitted = makeResult(quiz);
    api.startQuizAttempt.mockResolvedValueOnce(makeAttempt(quiz));
    api.saveQuizAnswers.mockResolvedValueOnce(open);
    api.submitQuizAttempt
      .mockRejectedValueOnce(new ApiError(0, "network_error"))
      .mockResolvedValueOnce(submitted);
    api.getQuizAttempt.mockRejectedValueOnce(new ApiError(0, "network_error")).mockResolvedValue(open);
    render(<PracticeQuizFlow courseId="course-1" />);
    await generate(user, quiz);
    await user.click(screen.getByRole("button", { name: "Quize başla" }));
    for (let index = 1; index <= 5; index++) await user.click(screen.getByRole("radio", { name: `Soru ${index}, B: Option B` }));
    await user.click(screen.getByRole("button", { name: "Yanıtları gönder ve puanla" }));
    await screen.findByRole("button", { name: "Önce deneme durumunu kontrol et" });
    expect(screen.getByRole("radio", { name: "Soru 1, B: Option B" })).toHaveProperty("disabled", true);
    await user.click(screen.getByRole("button", { name: "Önce deneme durumunu kontrol et" }));
    await screen.findByRole("button", { name: "Aynı gönderimi güvenle tamamla" });
    await user.click(screen.getByRole("button", { name: "Aynı gönderimi güvenle tamamla" }));
    await screen.findByRole("heading", { name: "Sonucun" });
    expect(api.saveQuizAnswers).toHaveBeenCalledTimes(1);
    expect(api.submitQuizAttempt).toHaveBeenCalledTimes(2);
    expect(api.submitQuizAttempt.mock.calls[0]![2]).toBe(api.submitQuizAttempt.mock.calls[1]![2]);
    expect(api.startQuizAttempt).toHaveBeenCalledTimes(1);
  });

  it("checks status after 409 and does not blindly repeat a submission while the attempt remains open", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const open = makeAttempt(quiz);
    api.startQuizAttempt.mockResolvedValueOnce(open);
    api.saveQuizAnswers.mockRejectedValueOnce(new ApiError(409, "quiz_attempt_submitted"));
    api.getQuizAttempt.mockResolvedValueOnce(open);
    render(<PracticeQuizFlow courseId="course-1" />);
    await generate(user, quiz);
    await user.click(screen.getByRole("button", { name: "Quize başla" }));
    for (let index = 1; index <= 5; index++) await user.click(screen.getByRole("radio", { name: `Soru ${index}, B: Option B` }));
    await user.click(screen.getByRole("button", { name: "Yanıtları gönder ve puanla" }));
    await screen.findByText(/Deneme hâlâ açık/);
    expect(api.submitQuizAttempt).not.toHaveBeenCalled();
    expect(api.saveQuizAnswers).toHaveBeenCalledTimes(1);
  });

  it("respects hidden answer visibility and rejects unauthorized attempt details", async () => {
    const user = userEvent.setup();
    const quiz = makeQuiz();
    const hidden = makeResult(quiz);
    hidden.answers = hidden.answers.map((answer) => ({ question_id: answer.question_id, selected_option_id: "a", correct_option_id: null, is_correct: null, explanation: null }));
    api.practiceQuizzes.mockResolvedValue({ items: [quiz], total: 1, limit: 20, offset: 0 });
    api.practiceQuizAttempts.mockResolvedValue({ items: [
      { id: "hidden-attempt", quiz_id: quiz.id, status: "submitted", started_at: hidden.started_at, submitted_at: hidden.submitted_at, score_points: 0, max_points: 5, score_percent: "0.00" },
      { id: "private-attempt", quiz_id: quiz.id, status: "submitted", started_at: hidden.started_at, submitted_at: hidden.submitted_at, score_points: 0, max_points: 5, score_percent: "0.00" },
    ], total: 2, limit: 20, offset: 0 });
    api.getQuizAttempt.mockResolvedValueOnce(hidden).mockRejectedValueOnce(new ApiError(404, "resource_not_found"));
    render(<PracticeQuizFlow courseId="course-1" />);
    await user.click(await screen.findByRole("button", { name: "Quizi aç" }));
    await screen.findByRole("heading", { name: "Sonucun" });
    expect(screen.getAllByText(/Seçtiğin yanıt:/)).toHaveLength(5);
    expect(screen.queryByText("Doğru seçenek: Option B")).toBeNull();
    expect(screen.queryByText("Parametreler girdiyi SQL yapısından ayırır.")).toBeNull();
    await user.click(screen.getAllByRole("button", { name: "Sonucu aç" })[1]!);
    await screen.findByText(/bulunamadı ya da erişimin yok/);
    expect(api.getQuizAttempt).toHaveBeenCalledWith("test-access-token", "private-attempt");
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
