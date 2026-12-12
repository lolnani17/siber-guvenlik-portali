"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { useSession } from "@/lib/session";
import { ApiError, describeError, errorText } from "@/lib/api";
import { formatDay } from "@/lib/courses";
import {
  canReuseRequestId,
  errorWithWait,
  formatWait,
  retryAllowedAt,
  type Conversation,
  conversations as listConversations,
  createConversation,
  groupThreads,
  linkCitations,
  messages as listMessages,
  prependOlder,
  rateAnswer,
  MODES,
  NOT_FOUND,
  sendMessage,
  type SourceReference,
  sourceLabel,
  type TutorMessage,
  type TutorMode,
} from "@/lib/tutor";
import { type TwinConfig, twinConfig } from "@/lib/twin";
import { type VoiceConfig, voiceConfig } from "@/lib/voice";
import { Icon } from "@/components/icons";
import { Notice, textLink } from "@/components/shell";
import { TwinVideoButton } from "@/components/twin-video";
import { ListenButton, MicButton } from "@/components/voice-controls";

/** A message as shown on screen: persisted ones plus the student's in-flight turn. */
type ChatItem = TutorMessage & {
  /** Set on turns this tab sent, so a failed one can be retried with the same request ID. */
  retry?: { requestId: string; mode: TutorMode; content: string; conversationId: string };
  localError?: string;
  localErrorCode?: string;
  /** Server ID of an answer delivered in this tab (its `id` stays the placeholder React key). */
  serverId?: string;
  /** Epoch ms from the server's Retry-After; the retry stays disabled until then. */
  retryAt?: number;
};

const SUGGESTIONS: { mode: TutorMode; text: string }[] = [
  { mode: "explain_topic", text: "Phishing saldırıları" },
  { mode: "answer_question", text: "Risk yönetimi çerçevesinin adımları nelerdir?" },
  { mode: "practice_question", text: "Erişim kontrolü" },
];

// A 429 is rejected before anything is stored; a lost response or unfinished poll is unknown.
const NOT_STORED = new Set(["tutor_rate_limited", "network_error", "pending_timeout"]);

const modeLabel = (mode: TutorMode | null) => MODES.find((m) => m.value === mode)?.label;

function CitationChip({ index, source }: { index: string; source?: SourceReference }) {
  return (
    <span title={source ? sourceLabel(source) : `Kaynak ${index}`} className="font-sans text-[0.95em] text-accent">
      [{index}]
    </span>
  );
}

function RetryButton({ onRetry, retryAt }: { onRetry?: () => void; retryAt?: number }) {
  const [now, setNow] = useState(() => Date.now());
  const waiting = retryAt !== undefined && retryAt > now;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [waiting]);
  if (!onRetry) return null;
  return (
    <div className="mt-2">
      <button onClick={onRetry} disabled={waiting} className={`${textLink} disabled:cursor-not-allowed disabled:text-muted disabled:no-underline`}>
        Tekrar dene
      </button>
      {waiting && <p className="mt-0.5 text-[13px] text-muted">{formatWait(retryAt - now)} sonra tekrar deneyebilirsin.</p>}
    </div>
  );
}

/** 👍/👎 under a completed answer, including "not in the sources" ones: those show which
 * topics the course material should cover. Clicking the chosen one again takes it back. */
function Rating({ value, onRate }: { value: -1 | 1 | null; onRate: (rating: -1 | 1 | null) => void }) {
  return (
    <div className="mt-3 flex items-center gap-1 text-[13px] text-muted">
      <span className="mr-1">İşine yaradı mı?</span>
      {([1, -1] as const).map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={value === option}
          aria-label={option === 1 ? "Faydalı" : "Faydalı değil"}
          onClick={() => onRate(value === option ? null : option)}
          className={`rounded-md border px-2 py-0.5 ${
            value === option ? "border-accent bg-accent-soft text-accent" : "border-border hover:border-accent"
          }`}
        >
          {option === 1 ? "👍" : "👎"}
        </button>
      ))}
    </div>
  );
}

function AssistantMessage({
  message,
  onRetry,
  onRate,
  listen,
}: {
  message: ChatItem;
  onRetry?: () => void;
  onRate?: (rating: -1 | 1 | null) => void;
  listen?: React.ReactNode;
}) {
  const sources = message.citations ?? [];
  if (message.status === "pending") {
    return (
      <div>
        <p className="flex items-center gap-2 text-[15px] text-ink-2">
          <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-accent" />
          Ders kaynakları taranıyor
        </p>
        <p className="mt-1 text-[13px] text-muted">Cevap genellikle 5–20 saniye sürer.</p>
      </div>
    );
  }
  if (message.status === "failed" || message.localError) {
    const icon = message.localErrorCode === "network_error" ? "wifiOff" : "alert";
    return (
      <div className="flex gap-3">
        <Icon name={icon} size={18} className="mt-0.5 shrink-0 text-accent" />
        <div>
          <p className="text-[15px] font-medium">{message.localError ?? errorText(message.error_code)}</p>
          {!NOT_STORED.has(message.localErrorCode ?? "") && (
            <p className="mt-1 text-[13px] text-muted">Sorun sohbet geçmişinde duruyor.</p>
          )}
          {!message.retry && (
            <p className="mt-1 text-[13px] text-muted">Soruyu yeniden yazarak gönderebilirsin.</p>
          )}
          <RetryButton onRetry={onRetry} retryAt={message.retryAt} />
        </div>
      </div>
    );
  }
  // The provider writes the "not in the sources" answer itself (contract §2); show it as sent.
  const noSource = !message.source_found && sources.length === 0;
  return (
    <div>
      {message.is_mock && (
        <p className="mb-2 inline-block rounded border border-border-strong bg-soft px-2 py-0.5 text-xs font-semibold text-ink-2">
          Geliştirme yanıtı, gerçek AI değil
        </p>
      )}
      <div className="answer">
        <ReactMarkdown
          components={{
            // Model output may echo poisoned source text; a remote image would leak the chat.
            img: () => null,
            a: ({ href, children }) => {
              const index = href?.startsWith("#kaynak-") ? href.slice(8) : null;
              return index ? <CitationChip index={index} source={sources[Number(index) - 1]} /> : <span>{children}</span>;
            },
          }}
        >
          {linkCitations(message.content ?? NOT_FOUND)}
        </ReactMarkdown>
      </div>
      {noSource && (
        <p className="mt-2 flex items-center gap-1.5 text-[13px] text-muted">
          <Icon name="info" size={14} />
          Bu cevap için ders kaynaklarında eşleşen bölüm bulunamadı.
        </p>
      )}
      {sources.length > 0 && (
        <ol className="mt-3 flex flex-wrap gap-3" aria-label="Kaynaklar">
          {sources.map((source, i) => (
            <li
              key={source.chunk_id}
              className="flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-[13px] font-medium text-ink-2"
            >
              <Icon name="file" size={16} className="text-muted" />[{i + 1}] {sourceLabel(source)}
            </li>
          ))}
        </ol>
      )}
      {listen}
      {onRate && <Rating value={message.feedback ?? null} onRate={onRate} />}
    </div>
  );
}

export function TutorChat({
  courseId,
  initialMode = "answer_question",
  initialDraft = "",
}: {
  courseId: string;
  initialMode?: TutorMode;
  /** Prefilled from another screen (e.g. "Hocayla ders"); never sent automatically. */
  initialDraft?: string;
}) {
  const { token, handleAuthError } = useSession();
  const [threads, setThreads] = useState<Conversation[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [mode, setMode] = useState<TutorMode>(initialMode);
  const [draft, setDraft] = useState(initialDraft.slice(0, 4000));
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [showThreads, setShowThreads] = useState(false);
  const [olderCursor, setOlderCursor] = useState<string | null>(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [voice, setVoice] = useState<VoiceConfig | null>(null);
  const [twin, setTwin] = useState<TwinConfig | null>(null);
  // Voice conversation: spoken questions are sent right away and answers are read aloud.
  // Text stays on screen either way, and typing keeps working in the same conversation.
  const [voiceChat, setVoiceChat] = useState(false);
  const voiceChatRef = useRef(false);
  const [autoPlayId, setAutoPlayId] = useState<string | null>(null);
  const busyRef = useRef(false); // state lags a render behind; a double Enter must not send twice
  const bottom = useRef<HTMLDivElement>(null);

  const fail = useCallback(
    (error: unknown) => {
      handleAuthError(error);
      return describeError(error);
    },
    [handleAuthError],
  );

  useEffect(() => {
    let active = true;
    voiceConfig(token(), courseId).then((config) => {
      if (active) setVoice(config);
    }).catch(handleAuthError);
    twinConfig(token(), courseId).then((config) => {
      if (active) setTwin(config);
    }).catch(handleAuthError);
    return () => { active = false; };
  }, [courseId, token, handleAuthError]);

  useEffect(() => {
    listConversations(token(), courseId)
      .then(setThreads)
      .catch((error) => setBanner(fail(error)));
  }, [courseId, token, fail]);

  const openThread = useCallback(
    async (id: string | null) => {
      setThreadId(id);
      setShowThreads(false);
      setItems([]);
      setOlderCursor(null);
      if (!id) return;
      try {
        const page = await listMessages(token(), id);
        setItems(page.items);
        setOlderCursor(page.nextBeforeId);
      } catch (error) {
        setBanner(fail(error));
      }
    },
    [token, fail],
  );

  async function loadOlder() {
    if (!threadId || !olderCursor || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const page = await listMessages(token(), threadId, olderCursor);
      setItems((all) => prependOlder(page.items, all));
      setOlderCursor(page.nextBeforeId);
    } catch (error) {
      setBanner(fail(error));
    } finally {
      setLoadingOlder(false);
    }
  }

  // Follow the conversation's end, but stay put when an older page is put in front.
  const lastId = items.at(-1)?.id;
  const lastStatus = items.at(-1)?.status;
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [lastId, lastStatus]);

  const patch = (id: string, change: Partial<ChatItem>) =>
    setItems((all) => all.map((m) => (m.id === id ? { ...m, ...change } : m)));

  const deliver = useCallback(
    async (placeholderId: string, retry: NonNullable<ChatItem["retry"]>) => {
      busyRef.current = true;
      setBusy(true);
      patch(placeholderId, { status: "pending", localError: undefined, retryAt: undefined, retry });
      try {
        const answer = await sendMessage(token, retry.conversationId, retry.requestId, retry.mode, retry.content);
        // Only a failure the backend marked retryable may be resent, with the same request ID.
        const again = answer.status === "failed" && answer.retryable ? retry : undefined;
        patch(placeholderId, { ...answer, id: placeholderId, serverId: answer.id, retry: again });
        if (voiceChatRef.current && answer.status === "completed") setAutoPlayId(answer.id);
      } catch (error) {
        patch(placeholderId, {
          status: "failed",
          localError: fail(error),
          localErrorCode: error instanceof ApiError ? error.code : undefined,
          retry: canReuseRequestId(error) ? retry : undefined,
          retryAt: retryAllowedAt(error) ?? undefined,
        });
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    },
    [token, fail],
  );

  const send = useCallback(
    async (text: string, chosenMode: TutorMode = mode) => {
      const content = text.trim();
      if (!content || busyRef.current) return;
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
          setBanner(errorWithWait(fail(error), error));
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
        { id: `user-${requestId}`, turn_index: 0, role: "user", mode: chosenMode, content, status: "completed", created_at: now },
        { id: placeholderId, turn_index: 0, role: "assistant", mode: null, content: null, status: "pending", created_at: now },
      ]);
      setDraft("");
      await deliver(placeholderId, { requestId, mode: chosenMode, content, conversationId });
    },
    [courseId, threadId, mode, token, deliver, fail],
  );

  const activeMode = MODES.find((m) => m.value === mode) ?? MODES[0]!;
  const activeThread = threads.find((t) => t.id === threadId);

  return (
    <div className="flex min-h-0 flex-1 flex-col md:flex-row">
      <aside
        className={`${showThreads ? "block" : "hidden"} border-b border-border bg-surface md:block md:w-[284px] md:shrink-0 md:border-r md:border-b-0`}
      >
        <nav aria-label="Sohbetler" className="flex flex-col p-4">
          <button
            onClick={() => openThread(null)}
            className="flex items-center gap-3 rounded-lg border border-border-strong px-4 py-2.5 text-left text-[15px] font-semibold hover:border-accent"
          >
            <Icon name="pen" size={20} /> Yeni sohbet
          </button>
          {threads.length === 0 && <p className="mt-4 px-2 text-[13px] text-muted">Henüz sohbet yok.</p>}
          {groupThreads(threads).map(([label, list]) => (
            <div key={label} className="mt-5">
              <p className="px-2 text-[13px] font-semibold text-muted">{label}</p>
              <ul className="mt-1.5 space-y-0.5">
                {list.map((t) => (
                  <li key={t.id}>
                    <button
                      onClick={() => openThread(t.id)}
                      aria-current={t.id === threadId ? "page" : undefined}
                      className={`w-full rounded-lg px-3 py-2 text-left ${t.id === threadId ? "bg-accent-soft" : "hover:bg-soft"}`}
                    >
                      <span className={`block truncate text-[15px] ${t.id === threadId ? "font-semibold" : "font-medium"}`}>
                        {t.title || "Adsız sohbet"}
                      </span>
                      <span className="block text-[13px] text-muted">{formatDay(t.last_message_at ?? t.created_at)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <div className="mt-8 border-t border-border px-2 pt-3 text-[13px]">
            <p className="font-medium text-ink-2">Dakikada 10, günde 200 soru sorabilirsin.</p>
            <p className="text-muted">Sohbetlerini yalnızca sen görürsün.</p>
          </div>
        </nav>
      </aside>

      <section className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 overflow-y-auto px-4">
          <div className="mx-auto max-w-[640px] space-y-7 py-6">
            <button
              className="rounded-md border border-border px-2 py-1 text-sm md:hidden"
              onClick={() => setShowThreads((v) => !v)}
              aria-expanded={showThreads}
            >
              Sohbetler
            </button>
            {activeThread && (
              <div>
                <h2 className="text-[17px] font-semibold">{activeThread.title || "Adsız sohbet"}</h2>
                <p className="text-[13px] text-muted">Cevaplar bu dersin kaynaklarından gelir.</p>
              </div>
            )}
            {banner && <Notice icon="alert">{banner}</Notice>}
            {olderCursor && (
              <button
                onClick={loadOlder}
                disabled={loadingOlder}
                className="mx-auto block rounded-md border border-border px-3 py-1.5 text-sm text-ink-2 hover:border-accent disabled:opacity-60"
              >
                {loadingOlder ? "Yükleniyor" : "Önceki mesajları göster"}
              </button>
            )}
            {items.length === 0 && !threadId && (
              <div className="pt-10">
                <p className="font-serif text-[28px] font-medium">Ne öğrenmek istersin?</p>
                <p className="mt-1 text-ink-2">Konu anlattırabilir, soru sorabilir ya da alıştırma sorusu isteyebilirsin.</p>
                <ul className="mt-6 space-y-2">
                  {SUGGESTIONS.map((s) => (
                    <li key={s.text}>
                      <button
                        onClick={() => {
                          setMode(s.mode);
                          void send(s.text, s.mode);
                        }}
                        className="flex w-full gap-4 rounded-lg border border-border bg-surface px-4 py-2.5 text-left text-sm hover:border-accent"
                      >
                        <span className="w-20 shrink-0 font-semibold text-accent">{modeLabel(s.mode)}</span>
                        {s.text}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {items.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="flex flex-col items-end gap-1">
                  {m.mode && m.mode !== "answer_question" && <span className="text-xs text-muted">{modeLabel(m.mode)}</span>}
                  <p className="max-w-[85%] rounded-xl bg-soft px-4 py-3 text-[15px] whitespace-pre-wrap">{m.content}</p>
                </div>
              ) : (
                <div key={m.id}>
                  <p className="mb-1.5 text-sm font-semibold">AI Tutor</p>
                  <AssistantMessage
                    message={m}
                    onRetry={m.retry && !busy ? () => deliver(m.id, m.retry!) : undefined}
                    onRate={
                      // Only answers that exist on the server: loaded, or delivered in this tab.
                      m.status === "completed" && !!m.content && (!!m.serverId || !m.id.startsWith("pending-"))
                        ? (rating) => {
                            const before = m.feedback ?? null;
                            patch(m.id, { feedback: rating });
                            rateAnswer(token(), m.serverId ?? m.id, rating).catch((error) => {
                              patch(m.id, { feedback: before }); // the server did not take it
                              setBanner(fail(error));
                            });
                          }
                        : undefined
                    }
                    listen={
                      m.status === "completed" && m.content ? (
                        <>
                          {voice?.speech_output && (
                            <ListenButton
                              messageId={m.serverId ?? m.id}
                              token={token}
                              voiceLabel={voice.voice_label ?? "Yapay ses"}
                              autoPlay={!!autoPlayId && (m.serverId ?? m.id) === autoPlayId}
                              onAuthError={handleAuthError}
                            />
                          )}
                          {twin?.video_output && (
                            <TwinVideoButton
                              messageId={m.serverId ?? m.id}
                              token={token}
                              videoLabel={twin.video_label ?? "Yapay zekâ ile üretilmiş video"}
                              voiceLabel={twin.voice_label ?? "Yapay ses"}
                              onAuthError={handleAuthError}
                            />
                          )}
                        </>
                      ) : null
                    }
                  />
                </div>
              ),
            )}
            <div ref={bottom} />
          </div>
        </div>

        <form
          className="sticky bottom-0 bg-background px-4 pt-2 pb-4"
          onSubmit={(e) => {
            e.preventDefault();
            void send(draft);
          }}
        >
          <div className="mx-auto max-w-[640px]">
            <div className="rounded-[10px] border border-border-strong bg-surface p-3 focus-within:border-accent">
              <div className="flex flex-wrap items-center gap-1.5">
              <div role="radiogroup" aria-label="İstek türü" className="flex gap-1.5">
                {MODES.map((m) => (
                  <button
                    key={m.value}
                    type="button"
                    role="radio"
                    aria-checked={mode === m.value}
                    onClick={() => setMode(m.value)}
                    className={`rounded-md px-4 py-1.5 text-sm font-semibold ${
                      mode === m.value ? "bg-accent-soft text-accent" : "text-muted hover:text-foreground"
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
                  className={`ml-auto rounded-md px-3 py-1.5 text-sm font-semibold ${
                    voiceChat ? "bg-accent-soft text-accent" : "text-muted hover:text-foreground"
                  }`}
                >
                  {voiceChat ? "Sesli sohbet açık" : "Sesli sohbet"}
                </button>
              )}
              </div>
              <div className="mt-2 flex items-end gap-2">
                <textarea
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void send(draft);
                    }
                  }}
                  rows={1}
                  maxLength={4000}
                  placeholder={activeMode.placeholder}
                  aria-label="Mesaj"
                  className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-1 py-2 text-[15px] outline-none placeholder:text-muted"
                />
                {voice?.speech_input && (
                  <MicButton
                    token={token}
                    disabled={busy}
                    onText={(text) =>
                      voiceChat ? void send(text) : setDraft((d) => (d.trim() ? `${d.trim()} ${text}` : text))
                    }
                    onError={setBanner}
                    onAuthError={handleAuthError}
                  />
                )}
                <button
                  type="submit"
                  disabled={busy || !draft.trim()}
                  aria-label={busy ? "Cevap bekleniyor" : "Gönder"}
                  className="grid h-9 w-9 place-items-center rounded-lg bg-foreground text-white disabled:bg-border-strong"
                >
                  <Icon name="send" size={18} />
                </button>
              </div>
            </div>
            <p className="mt-2 text-xs text-muted">
              Cevaplar yapay zeka tarafından ders kaynaklarından üretilir. Önemli bilgiyi kaynaktan doğrula.
            </p>
          </div>
        </form>
      </section>
    </div>
  );
}
