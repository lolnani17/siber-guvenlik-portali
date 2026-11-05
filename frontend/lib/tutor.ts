// Client for the tutor HTTP API (docs/contracts/tutor.md). Every call goes to /api on this
// origin; next.config.ts proxies it to FastAPI, so the browser needs no CORS setup.

export type Course = { id: string; code: string; term: string; title: string };

export type Conversation = {
  id: string;
  course_id: string;
  title: string | null;
  created_at: string;
  last_message_at: string | null;
};

export type TutorMode = "answer_question" | "explain_topic" | "practice_question";

/** Retrieval metadata; the answer's [n] mark refers to citations[n-1]. */
export type SourceReference = {
  document_id: string;
  chunk_id: string;
  title: string;
  section: string | null;
  page: number | null;
};

export type TutorMessage = {
  id: string;
  turn_index: number;
  role: "user" | "assistant";
  mode: TutorMode | null;
  content: string | null;
  status: "pending" | "completed" | "failed";
  source_found?: boolean | null;
  citations?: SourceReference[] | null;
  is_mock?: boolean;
  error_code?: string | null;
  retryable?: boolean;
  /** The student's rating: 1 helpful, -1 not helpful, null not rated. */
  feedback?: -1 | 1 | null;
  created_at: string;
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly retryAfter: number | null = null,
    readonly pendingMessageId: string | null = null,
  ) {
    super(`${status} ${code}`);
  }
}

const MESSAGES: Record<string, string> = {
  unauthorized: "Oturumun süresi doldu. Lütfen yeniden giriş yap.",
  student_role_required: "Tutor’u yalnızca öğrenci hesapları kullanabilir.",
  resource_not_found: "Bu sohbet bulunamadı ya da artık bu derse erişimin yok.",
  tutor_rate_limited: "Çok sık soru gönderdin. Biraz bekleyip tekrar dene.",
  tutor_provider_rate_limited: "Yapay zeka servisi şu an yoğun. Biraz sonra tekrar dene.",
  tutor_provider_unavailable: "Yapay zeka servisine şu an ulaşılamıyor. Biraz sonra tekrar dene.",
  provider_unavailable: "Yapay zeka servisine şu an ulaşılamıyor. Biraz sonra tekrar dene.",
  provider_rate_limited: "Yapay zeka servisi şu an yoğun. Biraz sonra tekrar dene.",
  tutor_provider_timeout: "Cevap çok uzun sürdü. Soruyu tekrar gönderebilirsin.",
  provider_timeout: "Cevap çok uzun sürdü. Soruyu tekrar gönderebilirsin.",
  tutor_provider_error: "Cevap üretilirken bir hata oldu. Soruyu tekrar gönderebilirsin.",
  provider_error: "Cevap üretilirken bir hata oldu. Soruyu tekrar gönderebilirsin.",
  validation_error: "Mesaj gönderilemedi. Daha kısa bir mesaj dene.",
};

export function errorText(code: string | null | undefined): string {
  return (code && MESSAGES[code]) || "Bir şeyler ters gitti. Biraz sonra tekrar dene.";
}

async function request<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(init.body ? { "Content-Type": "application/json" } : {}),
      },
    });
  } catch {
    throw new ApiError(0, "network_error");
  }
  if (response.status === 202) {
    const retry = Number(response.headers.get("Retry-After")) || 1;
    let pendingId: string | null = null;
    try {
      pendingId = (await response.json()).assistant_message_id ?? null;
    } catch {}
    throw new ApiError(202, "pending", retry, pendingId);
  }
  if (!response.ok) {
    let code = response.status === 401 ? "unauthorized" : "unknown";
    try {
      code = (await response.json()).code ?? code;
    } catch {}
    const retry = Number(response.headers.get("Retry-After")) || null;
    throw new ApiError(response.status, code, retry);
  }
  return response.json() as Promise<T>;
}

export async function enrolledCourses(token: string): Promise<Course[]> {
  return (await request<{ items: Course[] }>(token, "/courses/enrolled")).items;
}

export async function conversations(token: string, courseId: string): Promise<Conversation[]> {
  const query = new URLSearchParams({ course_id: courseId, limit: "50" });
  return (await request<{ items: Conversation[] }>(token, `/tutor/conversations?${query}`)).items;
}

export function createConversation(
  token: string,
  courseId: string,
  title: string,
): Promise<Conversation> {
  return request(token, "/tutor/conversations", {
    method: "POST",
    body: JSON.stringify({ course_id: courseId, title: title.slice(0, 120) }),
  });
}

export async function messages(token: string, conversationId: string): Promise<TutorMessage[]> {
  const { items } = await request<{ items: TutorMessage[] }>(
    token,
    `/tutor/conversations/${conversationId}/messages?limit=100`,
  );
  // A turn's user and assistant rows share created_at, and the API breaks that tie by id,
  // so order by turn with the student's message first.
  return items.toSorted(
    (a, b) => a.turn_index - b.turn_index || (a.role === "user" ? -1 : 1) - (b.role === "user" ? -1 : 1),
  );
}

const sleep = (seconds: number) => new Promise((r) => setTimeout(r, seconds * 1000));

/**
 * Send one student turn and resolve with the assistant message once it is no longer pending.
 * The same requestId must be reused when retrying after a network error (contract §3).
 */
export async function sendMessage(
  token: () => string,
  conversationId: string,
  requestId: string,
  mode: TutorMode,
  content: string,
): Promise<TutorMessage> {
  const body = JSON.stringify({ client_request_id: requestId, mode, content });
  let assistantId: string;
  let wait = 1;
  try {
    const sent = await request<{ assistant_message: TutorMessage }>(
      token(),
      `/tutor/conversations/${conversationId}/messages`,
      { method: "POST", body },
    );
    return sent.assistant_message;
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 202 || !error.pendingMessageId) {
      throw error;
    }
    assistantId = error.pendingMessageId;
    wait = error.retryAfter ?? 1;
  }
  // An earlier send with this ID is still generating: poll the history for its result.
  // The server reconciles a stuck generation after its lease (TUTOR_PENDING_LEASE_SECONDS,
  // 90 s by default); stop polling a little after that instead of spinning for minutes.
  for (let attempt = 0; attempt < 60; attempt++) {
    await sleep(wait);
    const answer = (await messages(token(), conversationId)).find((m) => m.id === assistantId);
    if (answer && answer.status !== "pending") return answer;
    wait = 2;
  }
  throw new ApiError(504, "tutor_provider_timeout");
}

/** Rate one of the student's own answers; null takes the rating back. */
export function rateAnswer(token: string, messageId: string, rating: -1 | 1 | null) {
  return request<TutorMessage>(token, `/tutor/messages/${messageId}/feedback`, {
    method: "PUT",
    body: JSON.stringify({ rating }),
  });
}
