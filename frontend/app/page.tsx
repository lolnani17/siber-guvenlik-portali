"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { User } from "oidc-client-ts";
import ReactMarkdown from "react-markdown";
import { userManager } from "@/lib/auth";
import { type VoiceConfig, voiceConfig } from "@/lib/voice";
import { ListenButton, MicButton } from "./voice-controls";
import {
  ApiError,
  type Conversation,
  type Course,
  conversations as listConversations,
  createConversation,
  enrolledCourses,
  errorText,
  messages as listMessages,
  rateAnswer,
  sendMessage,
  type SourceReference,
  type TutorMessage,
  type TutorMode,
} from "@/lib/tutor";

/** A message as shown on screen: persisted ones plus the student's in-flight turn. */
type ChatItem = TutorMessage & {
  /** Set on turns this tab sent, so a failed one can be retried with the same request ID. */
  retry?: { requestId: string; mode: TutorMode; content: string; conversationId: string };
  localError?: string;
  /** Server ID of an answer delivered in this tab (its `id` stays the placeholder React key). */
  serverId?: string;
};

const MODES: { value: TutorMode; label: string; placeholder: string }[] = [
  { value: "answer_question", label: "Soru sor", placeholder: "Sorunu yaz… (örn. Firewall ne işe yarar?)" },
  { value: "explain_topic", label: "Konu anlat", placeholder: "Hangi konuyu anlatayım? (örn. Phishing)" },
  {
    value: "practice_question",
    label: "Alıştırma",
    placeholder: "Hangi konuda soru sorayım? Ya da önceki soruya cevabını yaz.",
  },
];

const SUGGESTIONS: { mode: TutorMode; text: string }[] = [
  { mode: "explain_topic", text: "Phishing saldırıları" },
  { mode: "answer_question", text: "Risk yönetimi çerçevesinin adımları nelerdir?" },
  { mode: "practice_question", text: "Erişim kontrolü" },
];

const NOT_FOUND = "Ders kaynaklarında bu konuda bilgi bulamadım.";

// "[1]" becomes a link the markdown renderer turns into a citation chip.
function linkCitations(text: string): string {
  return text.replace(/\[(\d{1,2})\]/g, (_, n: string) => `[${n}](#kaynak-${n})`);
}

function sourceLabel(source: SourceReference): string {
  return source.page ? `${source.title}, s. ${source.page}` : source.title;
}

function CitationChip({ index, source }: { index: string; source?: SourceReference }) {
  return (
    <span
      title={source ? sourceLabel(source) : `Kaynak ${index}`}
      className="mx-0.5 inline-flex min-w-5 items-center justify-center rounded bg-accent-soft px-1 align-baseline text-[0.7rem] font-semibold text-accent"
    >
      {index}
    </span>
  );
}

function AssistantMessage({
  message,
  onRetry,
  listen,
  onRate,
}: {
  message: ChatItem;
  onRetry?: () => void;
  listen?: React.ReactNode;
  onRate?: (rating: -1 | 1 | null) => void;
}) {
  const sources = message.citations ?? [];
  if (message.status === "pending") {
    return (
      <p className="flex items-center gap-2 text-muted">
        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-accent" />
        Ders kaynakları taranıyor ve cevap yazılıyor…
      </p>
    );
  }
  if (message.status === "failed" || message.localError) {
    return (
      <div className="text-sm">
        <p className="text-red-700 dark:text-red-400">
          {message.localError ?? errorText(message.error_code)}
        </p>
        {onRetry && (
          <button onClick={onRetry} className="mt-2 font-medium text-accent hover:underline">
            Tekrar dene
          </button>
        )}
      </div>
    );
  }
  const notFound = !message.source_found;
  return (
    <div className={`answer max-w-none leading-relaxed ${notFound ? "text-muted" : ""}`}>
      {message.is_mock && (
        <p className="mb-2 inline-block rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">
          GELİŞTİRME MOCK YANITI
        </p>
      )}
      <ReactMarkdown
        components={{
          // Model output may echo poisoned source text; a remote image would leak the chat.
          img: () => null,
          a: ({ href, children }) => {
            const index = href?.startsWith("#kaynak-") ? href.slice(8) : null;
            return index ? (
              <CitationChip index={index} source={sources[Number(index) - 1]} />
            ) : (
              <span>{children}</span>
            );
          },
        }}
      >
        {linkCitations(message.content ?? NOT_FOUND)}
      </ReactMarkdown>
      {sources.length > 0 && (
        <ol className="mt-3 space-y-1 border-t border-border pt-2 text-xs text-muted">
          {sources.map((source, i) => (
            <li key={source.chunk_id} className="flex gap-2">
              <CitationChip index={String(i + 1)} source={source} />
              <span>{sourceLabel(source)}</span>
            </li>
          ))}
        </ol>
      )}
      <p className="mt-3 text-[0.7rem] text-muted">
        Yapay zeka tarafından üretildi; yalnızca ders kaynaklarına dayanır. Önemli bilgileri
        kaynağından kontrol et.
      </p>
      {listen}
      {onRate && (
        <div className="mt-2 flex items-center gap-1 text-xs text-muted">
          <span className="mr-1">Bu cevap işine yaradı mı?</span>
          {([1, -1] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={message.feedback === value}
              aria-label={value === 1 ? "Faydalı" : "Faydalı değil"}
              onClick={() => onRate(message.feedback === value ? null : value)}
              className={`rounded-full border px-2 py-0.5 ${
                message.feedback === value
                  ? "border-accent bg-accent-soft text-accent"
                  : "border-border hover:border-accent"
              }`}
            >
              {value === 1 ? "👍" : "👎"}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Home() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [courseId, setCourseId] = useState<string | null>(null);
  const [threads, setThreads] = useState<Conversation[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [mode, setMode] = useState<TutorMode>("answer_question");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [showThreads, setShowThreads] = useState(false);
  const [voice, setVoice] = useState<VoiceConfig | null>(null);
  // Voice conversation: spoken questions are sent right away and answers are read aloud.
  // Text stays on screen either way, and typing keeps working in the same conversation.
  const [voiceChat, setVoiceChat] = useState(false);
  const voiceChatRef = useRef(false);
  const [autoPlayId, setAutoPlayId] = useState<string | null>(null);
  const userRef = useRef<User | null>(null);
  const busyRef = useRef(false); // state lags a render behind; a double Enter must not send twice
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    userRef.current = user ?? null;
  }, [user]);
  const token = useCallback(() => userRef.current?.access_token ?? "", []);

  const handleError = useCallback((error: unknown): string => {
    if (error instanceof ApiError && error.status === 401) {
      setUser(null);
      return errorText("unauthorized");
    }
    if (error instanceof ApiError && error.status === 0) {
      return "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene.";
    }
    return errorText(error instanceof ApiError ? error.code : null);
  }, []);

  useEffect(() => {
    const manager = userManager();
    manager
      .getUser()
      .then((u) => setUser(u && !u.expired ? u : null))
      .catch(() => setUser(null));
    // Silent renew swaps in a fresh access token every few minutes.
    manager.events.addUserLoaded(setUser);
    return () => manager.events.removeUserLoaded(setUser);
  }, []);

  // Courses the student is enrolled in; one course is selected automatically.
  const signedIn = !!user;
  useEffect(() => {
    if (!signedIn) return;
    voiceConfig(token()).then(setVoice);
    enrolledCourses(token())
      .then((list) => {
        setCourses(list);
        setCourseId((current) => current ?? list[0]?.id ?? null);
      })
      .catch((error) => {
        setCourses([]);
        setBanner(handleError(error));
      });
  }, [signedIn, token, handleError]);

  useEffect(() => {
    if (!courseId) return;
    listConversations(token(), courseId)
      .then(setThreads)
      .catch((error) => setBanner(handleError(error)));
  }, [courseId, token, handleError]);

  const openThread = useCallback(
    async (id: string | null) => {
      setThreadId(id);
      setShowThreads(false);
      setItems([]);
      if (!id) return;
      try {
        setItems(await listMessages(token(), id));
      } catch (error) {
        setBanner(handleError(error));
      }
    },
    [token, handleError],
  );

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [items]);

  const patch = (id: string, change: Partial<ChatItem>) =>
    setItems((all) => all.map((m) => (m.id === id ? { ...m, ...change } : m)));

  const deliver = useCallback(
    async (placeholderId: string, retry: NonNullable<ChatItem["retry"]>) => {
      busyRef.current = true;
      setBusy(true);
      patch(placeholderId, { status: "pending", localError: undefined, retry });
      try {
        const answer = await sendMessage(
          token,
          retry.conversationId,
          retry.requestId,
          retry.mode,
          retry.content,
        );
        // A completed answer needs no retry; a failed one is retried with a new request ID
        // unless the backend marked it retryable (contract §3).
        const again =
          answer.status === "failed"
            ? { ...retry, requestId: answer.retryable ? retry.requestId : crypto.randomUUID() }
            : undefined;
        patch(placeholderId, { ...answer, id: placeholderId, serverId: answer.id, retry: again });
        if (voiceChatRef.current && answer.status === "completed") setAutoPlayId(answer.id);
      } catch (error) {
        // Only a lost response (network error) or a retryable 503 may be resent with the same
        // ID (contract §3). After a 504/502 the server has stored a final failure for that ID,
        // so resending it would only replay the failure: the next attempt needs a new ID.
        const status = error instanceof ApiError ? error.status : 0;
        const sameId = status === 0 || status === 503;
        patch(placeholderId, {
          status: "failed",
          localError: handleError(error),
          retry: sameId ? retry : { ...retry, requestId: crypto.randomUUID() },
        });
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    },
    [token, handleError],
  );

  const send = useCallback(
    async (text: string, chosenMode: TutorMode = mode) => {
      const content = text.trim();
      if (!content || busyRef.current || !courseId || !userRef.current) return;
      if (userRef.current.expired) {
        await userManager().signinRedirect();
        return;
      }
      busyRef.current = true;
      setBusy(true);
      setBanner(null);
      let conversationId = threadId;
      if (!conversationId) {
        try {
          const created = await createConversation(token(), courseId, content);
          conversationId = created.id;
          setThreadId(created.id);
          setThreads((all) => [created, ...all]);
        } catch (error) {
          setBanner(handleError(error));
          busyRef.current = false;
          setBusy(false);
          return;
        }
      }
      const requestId = crypto.randomUUID();
      const now = new Date().toISOString();
      const placeholderId = `pending-${requestId}`;
      setItems((all) => [
        ...all,
        {
          id: `user-${requestId}`,
          turn_index: 0,
          role: "user",
          mode: chosenMode,
          content,
          status: "completed",
          created_at: now,
        },
        {
          id: placeholderId,
          turn_index: 0,
          role: "assistant",
          mode: null,
          content: null,
          status: "pending",
          created_at: now,
        },
      ]);
      setDraft("");
      await deliver(placeholderId, { requestId, mode: chosenMode, content, conversationId });
    },
    [courseId, threadId, mode, token, deliver, handleError],
  );

  if (user === undefined) return null;

  if (!user) {
    return (
      <main className="grid flex-1 place-items-center px-4">
        <div className="w-full max-w-md rounded-xl border border-border bg-surface p-8">
          <h1 className="text-xl font-semibold">Siber Güvenlik Tutor</h1>
          <p className="mt-2 text-sm text-muted">
            Ders kaynaklarına dayanarak konu anlatır, sorularını cevaplar ve alıştırma sorusu
            sorar. Her cevapta hangi kaynağın hangi sayfasından alındığını görürsün.
          </p>
          {banner && <p className="mt-4 text-sm text-red-700 dark:text-red-400">{banner}</p>}
          <button
            onClick={() => userManager().signinRedirect()}
            className="mt-6 w-full rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white dark:text-black"
          >
            Giriş yap
          </button>
        </div>
      </main>
    );
  }

  const course = courses?.find((c) => c.id === courseId);
  const activeMode = MODES.find((m) => m.value === mode) ?? MODES[0];

  const threadList = (
    <nav aria-label="Sohbetler" className="flex flex-col gap-1 p-3">
      <button
        onClick={() => openThread(null)}
        className="mb-2 rounded-lg border border-border px-3 py-2 text-left text-sm font-medium hover:border-accent"
      >
        + Yeni sohbet
      </button>
      {threads.length === 0 && <p className="px-3 text-xs text-muted">Henüz sohbet yok.</p>}
      {threads.map((t) => (
        <button
          key={t.id}
          onClick={() => openThread(t.id)}
          aria-current={t.id === threadId ? "page" : undefined}
          className={`truncate rounded-lg px-3 py-2 text-left text-sm ${
            t.id === threadId ? "bg-accent-soft font-medium" : "hover:bg-accent-soft/60"
          }`}
        >
          {t.title || "Adsız sohbet"}
        </button>
      ))}
    </nav>
  );

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-3 border-b border-border bg-surface px-4 py-3">
        <button
          className="rounded-md border border-border px-2 py-1 text-sm md:hidden"
          onClick={() => setShowThreads((v) => !v)}
          aria-expanded={showThreads}
        >
          Sohbetler
        </button>
        <h1 className="font-semibold">Siber Güvenlik Tutor</h1>
        {courses && courses.length > 1 ? (
          <select
            value={courseId ?? ""}
            onChange={(e) => {
              setCourseId(e.target.value);
              setThreadId(null);
              setItems([]);
              setThreads([]);
            }}
            className="min-w-0 rounded-md border border-border bg-background px-2 py-1 text-sm"
            aria-label="Ders"
          >
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} · {c.title}
              </option>
            ))}
          </select>
        ) : (
          course && (
            <span className="hidden truncate text-sm text-muted sm:inline">
              {course.code} · {course.title}
            </span>
          )
        )}
        <div className="ml-auto flex items-center gap-3 text-sm text-muted">
          <span className="hidden sm:inline">{user.profile.preferred_username}</span>
          <button
            className="underline-offset-2 hover:underline"
            onClick={() => userManager().signoutRedirect({ id_token_hint: user.id_token })}
          >
            Çıkış
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {courseId && (
          <aside
            className={`${
              showThreads ? "block" : "hidden"
            } absolute inset-x-0 top-[57px] z-10 max-h-[60dvh] overflow-y-auto border-b border-border bg-surface md:static md:block md:max-h-none md:w-64 md:shrink-0 md:border-r md:border-b-0`}
          >
            {threadList}
          </aside>
        )}

        <main className="flex-1 overflow-y-auto px-4">
          <div className="mx-auto max-w-3xl space-y-6 py-6">
            {banner && (
              <p className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-300">
                {banner}
              </p>
            )}
            {courses === null && <p className="text-center text-muted">Dersler yükleniyor…</p>}
            {courses?.length === 0 && !banner && (
              <div className="pt-12 text-center">
                <p className="text-lg font-medium">Kayıtlı olduğun bir ders yok.</p>
                <p className="mt-1 text-sm text-muted">
                  Tutor’u kullanmak için dersin öğretmeninin seni derse eklemesi gerekiyor.
                </p>
              </div>
            )}
            {courseId && items.length === 0 && !threadId && (
              <div className="pt-12 text-center">
                <p className="text-lg font-medium">Ne öğrenmek istersin?</p>
                <p className="mt-1 text-sm text-muted">
                  Konu anlattırabilir, soru sorabilir ya da alıştırma sorusu isteyebilirsin.
                </p>
                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s.text}
                      onClick={() => {
                        setMode(s.mode);
                        send(s.text, s.mode);
                      }}
                      className="rounded-full border border-border bg-surface px-3 py-1.5 text-sm hover:border-accent"
                    >
                      {MODES.find((m) => m.value === s.mode)?.label}: {s.text}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {items.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="flex flex-col items-end gap-1">
                  {m.mode && m.mode !== "answer_question" && (
                    <span className="text-xs text-muted">
                      {MODES.find((x) => x.value === m.mode)?.label}
                    </span>
                  )}
                  <p className="max-w-[85%] rounded-2xl bg-accent-soft px-4 py-2 whitespace-pre-wrap">
                    {m.content}
                  </p>
                </div>
              ) : (
                <div key={m.id} className="rounded-xl border border-border bg-surface px-4 py-3">
                  <AssistantMessage
                    message={m}
                    onRetry={
                      m.retry && !busy ? () => deliver(m.id, m.retry!) : undefined
                    }
                    onRate={
                      // Only answers that exist on the server (loaded, or delivered in this tab).
                      m.status === "completed" &&
                      !!m.content &&
                      (!!m.serverId || !m.id.startsWith("pending-"))
                        ? (rating) => {
                            const id = m.serverId ?? m.id;
                            const before = m.feedback ?? null;
                            patch(m.id, { feedback: rating });
                            rateAnswer(token(), id, rating).catch(() => {
                              patch(m.id, { feedback: before });
                              setBanner("Geri bildirim kaydedilemedi. Biraz sonra tekrar dene.");
                            });
                          }
                        : undefined
                    }
                    listen={
                      voice?.speech_output && m.status === "completed" && m.content ? (
                        <ListenButton
                          messageId={m.serverId ?? m.id}
                          autoPlay={!!autoPlayId && (m.serverId ?? m.id) === autoPlayId}
                          token={token}
                          voiceLabel={voice.voice_label ?? "Yapay ses"}
                        />
                      ) : null
                    }
                  />
                </div>
              ),
            )}
            <div ref={bottom} />
          </div>
        </main>
      </div>

      {courseId && (
        <form
          className="border-t border-border bg-surface px-4 py-3"
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
        >
          <div className="mx-auto max-w-3xl">
            <div className="mb-2 flex flex-wrap items-center gap-1">
              <div role="radiogroup" aria-label="İstek türü" className="flex gap-1">
              {MODES.map((m) => (
                <button
                  key={m.value}
                  type="button"
                  role="radio"
                  aria-checked={mode === m.value}
                  onClick={() => setMode(m.value)}
                  className={`rounded-full px-3 py-1 text-xs font-medium ${
                    mode === m.value
                      ? "bg-accent text-white dark:text-black"
                      : "border border-border text-muted hover:border-accent"
                  }`}
                >
                  {m.label}
                </button>
              ))}
              </div>
              {voice?.speech_input && voice.speech_output && (
                <button
                  type="button"
                  role="switch"
                  aria-checked={voiceChat}
                  onClick={() => {
                    voiceChatRef.current = !voiceChat;
                    setVoiceChat(!voiceChat);
                  }}
                  title="Açıkken sesli sorun hemen gönderilir; cevap hem yazılı gösterilir hem sesli okunur."
                  className={`ml-auto rounded-full px-3 py-1 text-xs font-medium ${
                    voiceChat
                      ? "bg-accent text-white dark:text-black"
                      : "border border-border text-muted hover:border-accent"
                  }`}
                >
                  {voiceChat ? "🔊 Sesli sohbet açık" : "🔈 Sesli sohbet"}
                </button>
              )}
            </div>
            <div className="flex items-end gap-2">
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(draft);
                  }
                }}
                rows={1}
                maxLength={4000}
                placeholder={activeMode.placeholder}
                aria-label="Mesaj"
                className="max-h-40 min-h-11 flex-1 resize-none rounded-lg border border-border bg-background px-3 py-2.5 outline-none focus:border-accent"
              />
              {voice?.speech_input && (
                <MicButton
                  token={token}
                  disabled={busy}
                  onText={(text) =>
                    voiceChat
                      ? send(text)
                      : setDraft((d) => (d.trim() ? `${d.trim()} ${text}` : text))
                  }
                  onError={setBanner}
                />
              )}
              <button
                type="submit"
                disabled={busy || !draft.trim()}
                className="h-11 rounded-lg bg-accent px-4 text-sm font-medium text-white disabled:opacity-40 dark:text-black"
              >
                {busy ? "Yazıyor…" : "Gönder"}
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
