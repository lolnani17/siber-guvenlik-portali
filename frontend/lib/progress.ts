// Read-only clients for the M2 student and teacher progress endpoints.
import { request } from "@/lib/api";

export type QuizModeStatistics = {
  completed_attempts: number;
  distinct_completed_quizzes: number;
  scored_attempts: number;
  total_questions_answered: number;
  correct_answers: number;
  incorrect_answers: number;
  average_score_percent: number | null;
};

export type ScoreHistoryItem = {
  attempt_id: string;
  quiz_id: string;
  quiz_title: string;
  mode: "practice" | "teacher";
  started_at: string;
  submitted_at: string;
  score_points: number | null;
  max_points: number | null;
  score_percent: number | null;
};

export type TopicPerformance = {
  topic: string;
  questions_answered: number;
  correct_answers: number;
  incorrect_answers: number;
  success_percent: number;
};

export type StudentProgress = {
  course_id: string;
  completed_attempts: number;
  distinct_completed_quizzes: number;
  total_questions_answered: number;
  correct_answers: number;
  incorrect_answers: number;
  topic_performance: TopicPerformance[];
  chronological_score_history: { items: ScoreHistoryItem[]; total: number; limit: number; offset: number };
  difficulty_breakdown: { difficulty: "easy" | "medium" | "hard"; questions_answered: number; correct_answers: number; incorrect_answers: number; success_percent: number }[];
  practice_quiz_statistics: QuizModeStatistics;
  official_quiz_statistics: QuizModeStatistics;
  repeated_attempt_information: { quiz_id: string; quiz_title: string; mode: "practice" | "teacher"; completed_attempts: number; latest_submitted_at: string; latest_score_percent: number | null }[];
  recent_activity: ScoreHistoryItem[];
};

export type TeacherStudentProgress = {
  student_id: string;
  display_name: string;
  completed_attempts: number;
  distinct_completed_quizzes: number;
  practice_quiz_statistics: QuizModeStatistics;
  official_quiz_statistics: QuizModeStatistics;
  topic_performance: TopicPerformance[];
  repeated_attempt_information: StudentProgress["repeated_attempt_information"];
  chronological_score_history: ScoreHistoryItem[];
};

export type ClassModePerformance = {
  completed_attempts: number;
  distinct_quiz_student_completions: number;
  scored_attempts: number;
  students_with_scores: number;
  average_student_score_percent: number | null;
  total_questions_answered: number;
  correct_answers: number;
  incorrect_answers: number;
};

export type TeacherProgress = {
  course_id: string;
  enrolled_student_count: number;
  students_with_completed_quizzes: number;
  class_performance: { practice: ClassModePerformance; official: ClassModePerformance };
  practice_topic_performance: { topic: string; answered_question_samples: number; student_samples: number; correct_answers: number; incorrect_answers: number; success_percent: number }[];
  official_topic_performance: { topic: string; answered_question_samples: number; student_samples: number; correct_answers: number; incorrect_answers: number; success_percent: number }[];
  students: { items: TeacherStudentProgress[]; total: number; limit: number; offset: number };
};

export const studentProgress = (token: string, courseId: string, limit = 30, offset = 0) => {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return request<StudentProgress>(token, `/courses/${encodeURIComponent(courseId)}/progress/me?${query}`);
};

export const teacherProgress = (token: string, courseId: string, limit = 20, offset = 0) => {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return request<TeacherProgress>(token, `/courses/${encodeURIComponent(courseId)}/progress?${query}`);
};
