// Client for the tutor HTTP API (docs/contracts/tutor.md).
import { ApiError, request } from "@/lib/api";
import { formatDay } from "@/lib/courses";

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
  created_at: string;
};

export const MODES: { value: TutorMode; label: string; placeholder: string }[] = [
  { value: "answer_question", label: "Soru sor", placeholder: "Sorunu yaz (örn. Firewall ne işe yarar?)" },
  { value: "explain_topic", label: "Konu anlat", placeholder: "Hangi konuyu anlatayım? (örn. Phishing)" },
  {
    value: "practice_question",
    label: "Alıştırma",
    placeholder: "Hangi konuda soru sorayım? Ya da önceki soruya cevabını yaz.",
  },
];

export const NOT_FOUND = "Ders kaynaklarında bu konuda bilgi bulamadım.";

/** "[1]" becomes a link the markdown renderer turns into a citation chip. */
export function linkCitations(text: string): string {
  return text.replace(/\[(\d{1,2})\]/g, (_, n: string) => `[${n}](#kaynak-${n})`);
}

export function sourceLabel(source: SourceReference): string {
  const where = [source.section, source.page ? `s. ${source.page}` : null].filter(Boolean);
  return [source.title, ...where].join(", ");
}

/** A turn's user and assistant rows share created_at: order by turn, student first. */
export function sortMessages(items: TutorMessage[]): TutorMessage[] {
  const rank = (m: TutorMessage) => (m.role === "user" ? 0 : 1);
  return items.toSorted((a, b) => a.turn_index - b.turn_index || rank(a) - rank(b));
}

/**
 * Whether "Tekrar dene" may resend the same request ID (contract §3): a lost response or an
 * unfinished poll (status 0), a 429 (rejected before anything was stored) or a 503. After a
 * 502/504/409 the turn is terminal, so no retry is offered.
 */
export function canReuseRequestId(error: unknown): boolean {
  const status = error instanceof ApiError ? error.status : 0;
  return status === 0 || status === 429 || status === 503;
}

/** Groups conversations under "Bugün", "Dün" and "Daha önce" by their last activity. */
export function groupThreads(threads: Conversation[], now = new Date()): [string, Conversation[]][] {
  const groups = new Map<string, Conversation[]>();
  for (const thread of threads) {
    const day = formatDay(thread.last_message_at ?? thread.created_at, now);
    const label = day.startsWith("Bugün") ? "Bugün" : day.startsWith("Dün") ? "Dün" : "Daha önce";
    groups.set(label, [...(groups.get(label) ?? []), thread]);
  }
  return [...groups.entries()];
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

export type MessagePage = { items: TutorMessage[]; nextBeforeId: string | null };

/** Latest messages, or the page before `beforeId`; `nextBeforeId` is set while older ones exist. */
export async function messages(
  token: string,
  conversationId: string,
  beforeId: string | null = null,
): Promise<MessagePage> {
  const query = new URLSearchParams({ limit: "50" });
  if (beforeId) query.set("before_id", beforeId);
  const page = await request<{ items: TutorMessage[]; next_before_id: string | null }>(
    token,
    `/tutor/conversations/${conversationId}/messages?${query}`,
  );
  return { items: sortMessages(page.items), nextBeforeId: page.next_before_id };
}

/** Puts an older page in front of what is on screen; the on-screen copy of a message wins. */
export function prependOlder<T extends { id: string }>(older: T[], current: T[]): T[] {
  const shown = new Set(current.map((m) => m.id));
  return [...older.filter((m) => !shown.has(m.id)), ...current];
}

const sleep = (seconds: number) => new Promise((r) => setTimeout(r, seconds * 1000));

/**
 * Send one student turn and resolve with the assistant message once it is no longer pending.
 * 201 is a new or retried answer, 200 replays a finished one (possibly failed), and 202 means
 * the same request is still generating, so the history is polled (contract §3).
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
    const { items } = await messages(token(), conversationId);
    const answer = items.find((m) => m.id === assistantId);
    if (answer && answer.status !== "pending") return answer;
    wait = 2;
  }
  // Not a provider timeout: the turn may still finish, and resending the same ID replays it.
  throw new ApiError(0, "pending_timeout");
}
