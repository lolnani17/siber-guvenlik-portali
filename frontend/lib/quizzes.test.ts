import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import {
  generatePracticeQuiz,
  getQuizAttempt,
  practiceQuiz,
  practiceQuizAttempts,
  practiceQuizzes,
  saveQuizAnswers,
  startQuizAttempt,
  submitQuizAttempt,
} from "@/lib/quizzes";

afterEach(() => vi.unstubAllGlobals());

const sample = {
  id: "quiz-1",
  course_id: "course-1",
  mode: "practice",
  status: "published",
  topic: "SQL injection",
  difficulty: "medium",
  question_count: 5,
  questions: [],
  created_at: "2026-12-06T12:00:00Z",
};
type FetchCall = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

describe("M1.5 quiz API client", () => {
  it.each([200, 201])("accepts %s generation success without creating a second request", async (status) => {
    const fetchMock = vi.fn<FetchCall>(async () => new Response(JSON.stringify(sample), { status }));
    vi.stubGlobal("fetch", fetchMock);
    const result = await generatePracticeQuiz("token", "course/1", {
      client_request_id: "same-id",
      topic: "SQL injection",
      difficulty: "medium",
      question_count: 5,
    });
    expect(result.id).toBe("quiz-1");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]![0]).toBe("/api/v1/courses/course%2F1/practice-quizzes");
    expect(JSON.parse(String(fetchMock.mock.calls[0]![1]?.body))).toMatchObject({ client_request_id: "same-id" });
  });

  it("preserves 409 retryability and Retry-After for manual same-ID handling", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(
      JSON.stringify({ code: "generation_in_progress", retryable: true }),
      { status: 409, headers: { "Retry-After": "2" } },
    )));
    await expect(generatePracticeQuiz("token", "course-1", {
      client_request_id: "same-id", topic: "SQL", difficulty: "easy", question_count: 5,
    })).rejects.toMatchObject({
      status: 409,
      code: "generation_in_progress",
      retryAfter: 2,
      retryable: true,
    });
  });

  it("uses the M1 attempt endpoints and exact request fields", async () => {
    const fetchMock = vi.fn<FetchCall>(async () => new Response(JSON.stringify({ id: "ok" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await practiceQuizzes("token", "course-1");
    await practiceQuiz("token", "course-1", "quiz/1");
    await practiceQuizAttempts("token", "course-1", "quiz/1", 10, 20);
    await getQuizAttempt("token", "attempt/1");
    await startQuizAttempt("token", "quiz-1", "start-id");
    await saveQuizAnswers("token", "attempt-1", [{ question_id: "q1", selected_option_id: "b" }]);
    await submitQuizAttempt("token", "attempt-1", "submit-id");
    expect(fetchMock.mock.calls.map((call) => [call[0], call[1]?.method ?? "GET"])).toEqual([
      ["/api/v1/courses/course-1/practice-quizzes?limit=20&offset=0", "GET"],
      ["/api/v1/courses/course-1/practice-quizzes/quiz%2F1", "GET"],
      ["/api/v1/courses/course-1/practice-quizzes/quiz%2F1/attempts?limit=10&offset=20", "GET"],
      ["/api/v1/quiz-attempts/attempt%2F1", "GET"],
      ["/api/v1/quizzes/quiz-1/attempts", "POST"],
      ["/api/v1/quiz-attempts/attempt-1/answers", "PUT"],
      ["/api/v1/quiz-attempts/attempt-1/submit", "POST"],
    ]);
    expect(JSON.parse(String(fetchMock.mock.calls[4]![1]?.body))).toEqual({ client_request_id: "start-id" });
    expect(JSON.parse(String(fetchMock.mock.calls[5]![1]?.body))).toEqual({
      answers: [{ question_id: "q1", selected_option_id: "b" }],
    });
    expect(JSON.parse(String(fetchMock.mock.calls[6]![1]?.body))).toEqual({ client_request_id: "submit-id" });
  });

  it("keeps 409 conflicts terminal for the caller", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(
      JSON.stringify({ code: "idempotency_key_reused", retryable: false }),
      { status: 409 },
    )));
    await expect(generatePracticeQuiz("token", "course-1", {
      client_request_id: "same-id", topic: "SQL", difficulty: "easy", question_count: 5,
    })).rejects.toEqual(expect.objectContaining(new ApiError(409, "idempotency_key_reused", null, null, false)));
  });
});
