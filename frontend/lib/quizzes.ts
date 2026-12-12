// Client for M1 quiz attempts and the proposed M1.5 practice-generation API.
import { request } from "@/lib/api";

export type PracticeDifficulty = "easy" | "medium" | "hard";
export type PracticeQuizRequest = {
  client_request_id: string;
  topic: string;
  difficulty: PracticeDifficulty;
  question_count: 5 | 10 | 20;
};

export type QuizOption = { id: string; text: string };
export type QuizSource = {
  document_id: string;
  chunk_id: string;
  title: string;
  section: string | null;
  page: number | null;
};
export type PracticeQuizQuestion = {
  id: string;
  position: number;
  prompt: string;
  topic: string;
  difficulty: PracticeDifficulty;
  options: QuizOption[];
  sources: QuizSource[];
};
export type PracticeQuiz = {
  id: string;
  course_id: string;
  mode: "practice";
  status: "published";
  topic: string;
  difficulty: PracticeDifficulty;
  question_count: number;
  questions: PracticeQuizQuestion[];
  created_at: string;
};
export type PracticeQuizPage = {
  items: PracticeQuiz[];
  total: number;
  limit: number;
  offset: number;
};

export type PracticeAttemptSummary = {
  id: string;
  quiz_id: string;
  status: "in_progress" | "submitted";
  started_at: string;
  submitted_at: string | null;
  score_points: number | null;
  max_points: number | null;
  score_percent: string | null;
};
export type PracticeAttemptPage = {
  items: PracticeAttemptSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type AttemptAnswerResult = {
  question_id: string;
  selected_option_id: string | null;
  correct_option_id?: string | null;
  is_correct?: boolean | null;
  explanation?: string | null;
};
export type QuizAttemptQuestion = {
  id: string;
  position: number;
  prompt: string;
  options: QuizOption[];
  sources: QuizSource[];
};
export type QuizAttempt = {
  id: string;
  quiz_id: string;
  mode: "practice" | "teacher";
  status: string;
  started_at: string;
  submitted_at: string | null;
  score_points: number | null;
  max_points: number | null;
  score_percent: string | null;
  questions: QuizAttemptQuestion[];
  answers: AttemptAnswerResult[];
};

const coursePath = (courseId: string) => `/courses/${encodeURIComponent(courseId)}`;

/** 200 replay and 201 first success are both successful results. This never retries. */
export function generatePracticeQuiz(
  token: string,
  courseId: string,
  payload: PracticeQuizRequest,
): Promise<PracticeQuiz> {
  return request(token, `${coursePath(courseId)}/practice-quizzes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function practiceQuizzes(
  token: string,
  courseId: string,
  limit = 20,
  offset = 0,
): Promise<PracticeQuizPage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return request(token, `${coursePath(courseId)}/practice-quizzes?${query}`);
}

export function practiceQuiz(token: string, courseId: string, quizId: string): Promise<PracticeQuiz> {
  return request(token, `${coursePath(courseId)}/practice-quizzes/${encodeURIComponent(quizId)}`);
}

export function practiceQuizAttempts(
  token: string,
  courseId: string,
  quizId: string,
  limit = 20,
  offset = 0,
): Promise<PracticeAttemptPage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return request(
    token,
    `${coursePath(courseId)}/practice-quizzes/${encodeURIComponent(quizId)}/attempts?${query}`,
  );
}

export function getQuizAttempt(token: string, attemptId: string): Promise<QuizAttempt> {
  return request(token, `/quiz-attempts/${encodeURIComponent(attemptId)}`);
}

export function startQuizAttempt(
  token: string,
  quizId: string,
  clientRequestId: string,
): Promise<QuizAttempt> {
  return request(token, `/quizzes/${encodeURIComponent(quizId)}/attempts`, {
    method: "POST",
    body: JSON.stringify({ client_request_id: clientRequestId }),
  });
}

export function saveQuizAnswers(
  token: string,
  attemptId: string,
  answers: { question_id: string; selected_option_id: string }[],
): Promise<QuizAttempt> {
  return request(token, `/quiz-attempts/${encodeURIComponent(attemptId)}/answers`, {
    method: "PUT",
    body: JSON.stringify({ answers }),
  });
}

/** Same request ID is retained for manual retries after an unknown network outcome. */
export function submitQuizAttempt(
  token: string,
  attemptId: string,
  clientRequestId: string,
): Promise<QuizAttempt> {
  return request(token, `/quiz-attempts/${encodeURIComponent(attemptId)}/submit`, {
    method: "POST",
    body: JSON.stringify({ client_request_id: clientRequestId }),
  });
}
