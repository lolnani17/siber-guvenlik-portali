// Client for the M3 assignments and rubric grading API (backend/app/assignments).
import { ApiError, describeError, request } from "@/lib/api";

export type RubricCriterion = { criterion_id: string; description: string; max_points: number };
export type AssignmentStatus = "draft" | "published";
export type AssignmentCounts = { students: number; submitted: number; pending_approval: number; approved: number };
export type StudentSubmissionStatus = "not_submitted" | "submitted" | "graded";
export type Assignment = {
  id: string;
  course_id: string;
  title: string;
  instructions: string;
  due_at: string | null;
  status: AssignmentStatus;
  rubric: RubricCriterion[];
  max_points: number;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  /** Teacher/admin only; null for students. */
  counts: AssignmentCounts | null;
  /** Student only; null for teachers. */
  submission_status: StudentSubmissionStatus | null;
};
export type AssignmentList = { items: Assignment[]; total: number };
export type AssignmentInput = {
  title: string;
  instructions: string;
  due_at: string | null;
  rubric: RubricCriterion[];
};

export type CriterionGrade = { criterion_id: string; points: number; max_points: number; feedback: string | null };
export type Grade = {
  criteria: CriterionGrade[];
  overall_feedback: string | null;
  total_points: number;
  max_points: number;
  graded_at: string;
  approved_at: string | null;
};
export type StudentSubmission = {
  id: string;
  assignment_id: string;
  text: string;
  submitted_at: string;
  updated_at: string;
  status: "submitted" | "graded";
  grade: Grade | null;
};
export type TeacherSubmissionStatus = "submitted" | "pending_approval" | "approved";
export type TeacherSubmission = {
  id: string;
  assignment_id: string;
  text: string;
  submitted_at: string;
  updated_at: string;
  status: TeacherSubmissionStatus;
  grade: Grade | null;
};
export type RosterItem = { student: { user_id: string; display_name: string }; submission: TeacherSubmission | null };
export type Roster = {
  items: RosterItem[];
  total: number;
  /** Whether this server offers AI grade suggestions on the grading screen. */
  ai_suggestions_enabled: boolean;
};
export type GradeInput = {
  criteria: { criterion_id: string; points: number; feedback?: string | null }[];
  overall_feedback?: string | null;
};

export type AiCriterionSuggestion = { criterion_id: string; points: number; max_points: number; rationale: string };
/**
 * A model's rubric suggestion for the teacher. It is never a grade: it is not saved as one,
 * never approved and never shown to the student. `label` is the server's disclaimer text.
 */
export type AiGradeSuggestion = {
  id: string;
  submission_id: string;
  state: "suggested" | "failed";
  criteria: AiCriterionSuggestion[] | null;
  total_points: number | null;
  overall_rationale: string | null;
  error_code: string | null;
  model: string | null;
  prompt_version: string | null;
  created_at: string;
  /** The student changed the text after this suggestion was made. */
  stale: boolean;
  label: string;
};

export const SUBMISSION_MAX_LENGTH = 20_000;
export const RUBRIC_MIN_ROWS = 1;
export const RUBRIC_MAX_ROWS = 20;
export const CRITERION_MAX_POINTS = 100;
export const CRITERION_ID_PATTERN = /^[a-z0-9][a-z0-9_-]{0,39}$/;

const enc = encodeURIComponent;
const assignmentsPath = (courseId: string) => `/courses/${enc(courseId)}/assignments`;

export const listAssignments = (token: string, courseId: string) =>
  request<AssignmentList>(token, assignmentsPath(courseId));

export const getAssignment = (token: string, courseId: string, assignmentId: string) =>
  request<Assignment>(token, `${assignmentsPath(courseId)}/${enc(assignmentId)}`);

export const createAssignment = (token: string, courseId: string, input: AssignmentInput) =>
  request<Assignment>(token, assignmentsPath(courseId), { method: "POST", body: JSON.stringify(input) });

/** Drafts only; a published assignment answers 409 assignment_not_draft. */
export const updateAssignment = (
  token: string,
  courseId: string,
  assignmentId: string,
  input: Partial<AssignmentInput>,
) =>
  request<Assignment>(token, `${assignmentsPath(courseId)}/${enc(assignmentId)}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });

export const publishAssignment = (token: string, courseId: string, assignmentId: string) =>
  request<Assignment>(token, `${assignmentsPath(courseId)}/${enc(assignmentId)}/publish`, { method: "POST" });

/** The student's own submission, or null when nothing was submitted yet (404). */
export async function getMySubmission(token: string, assignmentId: string): Promise<StudentSubmission | null> {
  try {
    return await request<StudentSubmission>(token, `/assignments/${enc(assignmentId)}/submissions/me`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/** 201 first submit, 200 update or replay. Never retries; the caller keeps the id for a manual retry. */
export const submitMySubmission = (token: string, assignmentId: string, clientRequestId: string, text: string) =>
  request<StudentSubmission>(token, `/assignments/${enc(assignmentId)}/submissions/me`, {
    method: "PUT",
    body: JSON.stringify({ client_request_id: clientRequestId, text }),
  });

export const listSubmissions = (token: string, courseId: string, assignmentId: string) =>
  request<Roster>(token, `${assignmentsPath(courseId)}/${enc(assignmentId)}/submissions`);

export const saveGrade = (token: string, submissionId: string, input: GradeInput) =>
  request<RosterItem>(token, `/assignment-submissions/${enc(submissionId)}/grade`, {
    method: "PUT",
    body: JSON.stringify(input),
  });

export const approveGrade = (token: string, submissionId: string) =>
  request<RosterItem>(token, `/assignment-submissions/${enc(submissionId)}/grade/approve`, { method: "POST" });

const aiSuggestionPath = (submissionId: string) => `/assignment-submissions/${enc(submissionId)}/ai-grade-suggestion`;

/** The latest AI suggestion for a submission, or null when none was requested yet (404). */
export async function getAiGradeSuggestion(token: string, submissionId: string): Promise<AiGradeSuggestion | null> {
  try {
    return await request<AiGradeSuggestion>(token, aiSuggestionPath(submissionId));
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/** Asks the model for a new suggestion (201). Can take ~40 s; never retries on its own. */
export const requestAiGradeSuggestion = (token: string, submissionId: string) =>
  request<AiGradeSuggestion>(token, aiSuggestionPath(submissionId), { method: "POST" });

const AI_MESSAGES: Record<string, string> = {
  ai_suggestions_disabled: "AI önerisi bu sunucuda kapalı.",
  grade_finalized: "Not onaylandı; öneri artık gerekmiyor.",
  rate_limited: "Çok sık istendi; biraz sonra tekrar deneyin.",
  provider_rate_limited: "AI sağlayıcısı şu an yoğun; biraz sonra tekrar deneyin.",
  provider_timeout: "Öneri zamanında tamamlanamadı.",
  provider_outcome_unknown: "Öneri zamanında tamamlanamadı.",
  invalid_suggestion: "AI'nın önerisi rubriğe uymadı; tekrar deneyebilirsiniz.",
  provider_unavailable: "AI sağlayıcısına ulaşılamadı.",
};

/** Turkish message for an AI suggestion error code (problem+json or a stored error_code), if known. */
export const aiSuggestionCodeText = (code: string | null | undefined): string | null =>
  (code && AI_MESSAGES[code]) || null;

/** Turkish message for an AI suggestion request error; falls back to the assignment messages. */
export function aiSuggestionErrorText(error: unknown): string {
  return (error instanceof ApiError && aiSuggestionCodeText(error.code)) || assignmentErrorText(error);
}

const MESSAGES: Record<string, string> = {
  deadline_passed: "Son teslim tarihi geçti.",
  submission_locked: "Hocan puanlamaya başladığı için teslim artık değiştirilemez.",
  assignment_not_draft: "Yayımlanmış ödev düzenlenemez.",
  assignment_not_published: "Bu ödev henüz yayımlanmadı.",
  rubric_locked: "İlk teslimden sonra rubrik değiştirilemez.",
  grade_finalized: "Not onaylandı, artık değiştirilemez.",
  grade_missing: "Önce taslak puanı kaydedin.",
  // A reused key means the client must send a fresh id; the user only sees a generic error.
  idempotency_key_reused: "Teslim kaydedilemedi. Lütfen tekrar dene.",
  validation_error: "Gönderilen bilgi geçersiz. Alanları kontrol edip tekrar dene.",
};
const STATUS_MESSAGES: Record<number, string> = {
  403: "Bu işlem için yetkin yok.",
  404: "Ödev bulunamadı ya da bu derse erişimin yok.",
  422: "Gönderilen bilgi geçersiz. Alanları kontrol edip tekrar dene.",
};

/**
 * Turkish message for an assignment API error: assignment codes first, then 403/404/422 by
 * status (their codes are generic or tutor-specific), then the shared messages (401, network).
 */
export function assignmentErrorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (MESSAGES[error.code]) return MESSAGES[error.code]!;
    if (STATUS_MESSAGES[error.status]) return STATUS_MESSAGES[error.status]!;
  }
  return describeError(error);
}

export const rubricTotal = (rubric: readonly { max_points: number }[]) =>
  rubric.reduce((sum, row) => sum + (Number.isFinite(row.max_points) ? row.max_points : 0), 0);

const TR_ASCII: Record<string, string> = { ç: "c", ğ: "g", ı: "i", İ: "i", ö: "o", ş: "s", ü: "u" };

/** URL-safe criterion id from a description ("Girdi doğrulaması" → "girdi-dogrulamasi"). */
export function slugify(text: string): string {
  return text
    .replace(/[çğıİöşü]/gi, (ch) => TR_ASCII[ch] ?? TR_ASCII[ch.toLocaleLowerCase("tr-TR")] ?? ch)
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40)
    .replace(/-+$/g, "");
}

/**
 * Fills in missing criterion ids: keeps valid existing ids, otherwise derives one from the
 * description, falling back to kriter-N. Ids are made unique within the rubric.
 */
export function assignCriterionIds(rows: readonly { criterion_id: string; description: string }[]): string[] {
  const used = new Set<string>();
  return rows.map((row, index) => {
    const existing = row.criterion_id.trim();
    let base = CRITERION_ID_PATTERN.test(existing) ? existing : slugify(row.description);
    if (!CRITERION_ID_PATTERN.test(base)) base = `kriter-${index + 1}`;
    let id = base;
    for (let n = 2; used.has(id); n++) id = `${base.slice(0, 36)}-${n}`;
    used.add(id);
    return id;
  });
}

const pad = (n: number) => String(n).padStart(2, "0");

/** "2026-12-10T23:59" (datetime-local, browser time zone) → "2026-12-10T23:59:00+03:00". */
export function localInputToIso(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  const offset = -date.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const abs = Math.abs(offset);
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:00${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`
  );
}

/** ISO timestamp → datetime-local value in the browser time zone. */
export function isoToLocalInput(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export const formatDateTime = (iso: string) =>
  new Intl.DateTimeFormat("tr-TR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));

/** Integer in 0..max, or null when the input is empty, fractional or out of range. */
export function parsePoints(value: string, max: number): number | null {
  if (!/^\d+$/.test(value.trim())) return null;
  const points = Number(value.trim());
  return points >= 0 && points <= max ? points : null;
}
