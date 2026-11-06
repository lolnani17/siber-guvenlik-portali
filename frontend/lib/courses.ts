// Profile, course and enrollment endpoints (backend/app/users, backend/app/courses).
import { ApiError, describeError, request } from "@/lib/api";

export type Profile = { id: string; display_name: string; roles: string[] };
export type Course = { id: string; code: string; term: string; title: string };
export type EnrolledStudent = { student_user_id: string; display_name: string; enrolled_at: string };
export type NewCourse = Pick<Course, "code" | "term" | "title">;

type Page<T> = { items: T[]; total: number };

export const me = (token: string) => request<Profile>(token, "/me");

export const enrolledCourses = async (token: string) =>
  (await request<Page<Course>>(token, "/courses/enrolled")).items;

export const managedCourses = async (token: string) =>
  (await request<Page<Course>>(token, "/courses/managed")).items;

export const course = (token: string, courseId: string) =>
  request<Course>(token, `/courses/${courseId}`);

export const createCourse = (token: string, input: NewCourse) =>
  request<Course>(token, "/courses", { method: "POST", body: JSON.stringify(input) });

export const students = async (token: string, courseId: string) =>
  (await request<Page<EnrolledStudent>>(token, `/courses/${courseId}/enrollments?limit=100`)).items;

export const enroll = (token: string, courseId: string, studentUserId: string) =>
  request(token, `/courses/${courseId}/enrollments`, {
    method: "POST",
    body: JSON.stringify({ student_user_id: studentUserId }),
  });

export const unenroll = (token: string, courseId: string, studentUserId: string) =>
  request<void>(token, `/courses/${courseId}/enrollments/${studentUserId}`, { method: "DELETE" });

/** Teachers and admins land on their managed courses, everyone else on their enrolled ones. */
export function homePathFor(roles: readonly string[]): string {
  return roles.includes("teacher") || roles.includes("admin") ? "/hoca" : "/dersler";
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export const isUuid = (value: string) => UUID.test(value.trim());

export function formatDay(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const days = Math.round(
    (Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) -
      Date.UTC(date.getFullYear(), date.getMonth(), date.getDate())) /
      86_400_000,
  );
  const time = date.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  if (days === 0) return `Bugün ${time}`;
  if (days === 1) return `Dün ${time}`;
  return date.toLocaleDateString("tr-TR", { day: "numeric", month: "long" });
}

const ENROLL_ERRORS: Record<number, string> = {
  404: "Bu ID ile öğrenci bulunamadı ya da hesabın öğrenci rolü yok.",
  409: "Bu öğrenci derse zaten kayıtlı.",
  503: "Öğrenci hesabı şu an doğrulanamadı. Biraz sonra tekrar dene.",
};

const CREATE_COURSE_ERRORS: Record<number, string> = {
  409: "Bu kod ve dönemle bir ders zaten var.",
};

const byStatus = (table: Record<number, string>) => (error: unknown) =>
  (error instanceof ApiError && table[error.status]) || describeError(error);

/** The enrollment API answers with a status only; say what it means for this form. */
export const enrollErrorText = byStatus(ENROLL_ERRORS);
export const createCourseErrorText = byStatus(CREATE_COURSE_ERRORS);
