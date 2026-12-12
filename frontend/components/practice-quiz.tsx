"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, describeError } from "@/lib/api";
import { useSession } from "@/lib/session";
import {
  generatePracticeQuiz,
  getQuizAttempt,
  practiceQuizAttempts,
  practiceQuizzes,
  saveQuizAnswers,
  startQuizAttempt,
  submitQuizAttempt,
  type PracticeDifficulty,
  type PracticeQuiz,
  type PracticeAttemptSummary,
  type PracticeQuizRequest,
  type QuizAttempt,
} from "@/lib/quizzes";
import { Notice, primaryButton } from "@/components/shell";

type Screen = "form" | "preview" | "attempt" | "result";

function quizErrorText(error: unknown): string {
  if (!(error instanceof ApiError)) return describeError(error);
  const messages: Record<string, string> = {
    insufficient_course_material: "Bu konu için derste yeterli kaynak bulunamadı. Başka bir konu deneyebilirsin.",
    invalid_generated_quiz: "Üretilen sorular doğrulanamadı. Yeni bir istek deneyebilirsin.",
    provider_outcome_unknown: "Üretimin sonucu doğrulanamadı. Aynı isteği yeniden göndermiyoruz.",
    provider_timeout: "Quiz üretimi zaman aşımına uğradı. Aynı istek yeniden çalıştırılmayacak.",
    provider_unavailable: "Yapay zeka servisi şu an kullanılamıyor.",
    provider_rate_limited: "Yapay zeka servisi yoğun. Bekleme süresi dolunca aynı isteği deneyebilirsin.",
    generation_in_progress: "Aynı quiz isteği hâlâ hazırlanıyor. Bekleme süresi dolunca aynı isteği kontrol et.",
    idempotency_key_reused: "Bu istek kimliği farklı quiz bilgileriyle daha önce kullanılmış. Yeni istek başlat.",
    student_role_required: "Quiz oluşturmak için öğrenci hesabı gerekir.",
    resource_not_found: "Ders veya quiz bulunamadı ya da erişimin yok.",
    validation_error: "Quiz isteği geçersiz. Bilgileri kontrol edip tekrar dene.",
  };
  return messages[error.code] ?? describeError(error);
}

function optionLabel(index: number): string {
  return String.fromCharCode(65 + index);
}

export function PracticeQuizFlow({ courseId }: { courseId: string }) {
  const { token, handleAuthError } = useSession();
  const [topic, setTopic] = useState("");
  const [difficulty, setDifficulty] = useState<PracticeDifficulty>("medium");
  const [questionCount, setQuestionCount] = useState<5 | 10 | 20>(5);
  const [items, setItems] = useState<PracticeQuiz[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [quiz, setQuiz] = useState<PracticeQuiz | null>(null);
  const [attempt, setAttempt] = useState<QuizAttempt | null>(null);
  const [result, setResult] = useState<QuizAttempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [screen, setScreen] = useState<Screen>("form");
  const [busy, setBusy] = useState<"generate" | "start" | "submit" | "history" | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [retryableGeneration, setRetryableGeneration] = useState(false);
  const [retryAt, setRetryAt] = useState<number | null>(null);
  const [waitSeconds, setWaitSeconds] = useState(0);
  const [retryableSubmit, setRetryableSubmit] = useState(false);
  const [attemptHistory, setAttemptHistory] = useState<PracticeAttemptSummary[]>([]);
  const [attemptHistoryTotal, setAttemptHistoryTotal] = useState(0);
  const [attemptHistoryOffset, setAttemptHistoryOffset] = useState(0);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [statusCheckOnly, setStatusCheckOnly] = useState(false);
  const generationRequest = useRef<PracticeQuizRequest | null>(null);
  const attemptRequestId = useRef<string | null>(null);
  const submissionRequestId = useRef<string | null>(null);
  const pendingSubmission = useRef<{ requestId: string; answers: { question_id: string; selected_option_id: string }[]; resumeAllowed: boolean } | null>(null);

  const loadPrevious = useCallback(async () => {
    try {
      const page = await practiceQuizzes(token(), courseId);
      setItems(page.items);
      setListError(null);
    } catch (error) {
      handleAuthError(error);
      setListError(quizErrorText(error));
    }
  }, [token, courseId, handleAuthError]);

  useEffect(() => {
    void Promise.resolve().then(loadPrevious);
  }, [loadPrevious]);

  useEffect(() => {
    if (retryAt === null) {
      return;
    }
    const update = () => setWaitSeconds(Math.max(0, Math.ceil((retryAt - Date.now()) / 1000)));
    const initialUpdate = window.setTimeout(update, 0);
    const timer = window.setInterval(update, 250);
    return () => {
      window.clearTimeout(initialUpdate);
      window.clearInterval(timer);
    };
  }, [retryAt]);

  const generate = async () => {
    if (busy) return;
    const payload = generationRequest.current ?? {
      client_request_id: crypto.randomUUID(),
      topic: topic.trim(),
      difficulty,
      question_count: questionCount,
    };
    generationRequest.current = payload;
    setBusy("generate");
    setErrorMessage(null);
    setRetryableSubmit(false);
    try {
      // request() accepts both 201 first success and 200 idempotent replay as success.
      const generated = await generatePracticeQuiz(token(), courseId, payload);
      generationRequest.current = null;
      setRetryableGeneration(false);
      setRetryAt(null);
      setQuiz(generated);
      setAttempt(null);
      setResult(null);
      setAnswers({});
      setScreen("preview");
      await loadPrevious();
    } catch (error) {
      handleAuthError(error);
      const canRetry =
        error instanceof ApiError && (error.retryable || error.code === "network_error");
      setRetryableGeneration(canRetry);
      if (canRetry && error instanceof ApiError && error.retryAfter) {
        setRetryAt(Date.now() + error.retryAfter * 1000);
      } else {
        setRetryAt(null);
      }
      if (!canRetry) generationRequest.current = null;
      setErrorMessage(quizErrorText(error));
    } finally {
      setBusy(null);
    }
  };

  const startAttempt = async () => {
    if (!quiz || busy) return;
    setBusy("start");
    setErrorMessage(null);
    attemptRequestId.current ??= crypto.randomUUID();
    try {
      const started = await startQuizAttempt(token(), quiz.id, attemptRequestId.current);
      setAttempt(started);
      setAnswers({});
      submissionRequestId.current = null;
      pendingSubmission.current = null;
      setScreen("attempt");
    } catch (error) {
      handleAuthError(error);
      setErrorMessage(quizErrorText(error));
    } finally {
      setBusy(null);
    }
  };

  const showAttemptResult = (saved: QuizAttempt) => {
    setAttempt(saved);
    setResult(saved);
    setAnswers(Object.fromEntries(saved.answers.flatMap((answer) =>
      answer.selected_option_id ? [[answer.question_id, answer.selected_option_id]] : [],
    )));
    setScreen(saved.status === "submitted" ? "result" : "attempt");
  };

  const loadOlderAttempts = async (selectedQuiz: PracticeQuiz, offset: number) => {
    try {
      const page = await practiceQuizAttempts(token(), courseId, selectedQuiz.id, 20, offset);
      setAttemptHistory((current) => offset === 0 ? page.items : [...current, ...page.items]);
      setAttemptHistoryTotal(page.total);
      setAttemptHistoryOffset(offset + page.items.length);
      setHistoryError(null);
    } catch (error) {
      handleAuthError(error);
      setHistoryError(quizErrorText(error));
    }
  };

  const refreshAttemptHistory = async (selectedQuiz: PracticeQuiz) => {
    try {
      const page = await practiceQuizAttempts(token(), courseId, selectedQuiz.id);
      setAttemptHistory(page.items);
      setAttemptHistoryTotal(page.total);
      setAttemptHistoryOffset(page.items.length);
    } catch (error) {
      handleAuthError(error);
      setHistoryError(quizErrorText(error));
    }
  };

  const openQuiz = async (selected: PracticeQuiz) => {
    if (busy) return;
    setBusy("history");
    setQuiz(selected);
    setAttempt(null);
    setResult(null);
    setAnswers({});
    setErrorMessage(null);
    setAttemptHistory([]);
    setAttemptHistoryTotal(0);
    setAttemptHistoryOffset(0);
    setHistoryError(null);
    setRetryableGeneration(false);
    generationRequest.current = null;
    attemptRequestId.current = null;
    submissionRequestId.current = null;
    pendingSubmission.current = null;
    try {
      const page = await practiceQuizAttempts(token(), courseId, selected.id);
      setAttemptHistory(page.items);
      setAttemptHistoryTotal(page.total);
      setAttemptHistoryOffset(page.items.length);
      const defaultAttempt = page.items.find((item) => item.status === "submitted") ?? page.items[0];
      if (defaultAttempt) {
        const saved = await getQuizAttempt(token(), defaultAttempt.id);
        showAttemptResult(saved);
      } else {
        setScreen("preview");
      }
    } catch (error) {
      handleAuthError(error);
      setScreen("preview");
      setHistoryError(quizErrorText(error));
    } finally {
      setBusy(null);
    }
  };

  const selectHistoryAttempt = async (summary: PracticeAttemptSummary) => {
    if (busy) return;
    setBusy("history");
    setErrorMessage(null);
    try {
      const saved = await getQuizAttempt(token(), summary.id);
      showAttemptResult(saved);
      submissionRequestId.current = null;
      pendingSubmission.current = null;
    } catch (error) {
      handleAuthError(error);
      setErrorMessage(quizErrorText(error));
    } finally {
      setBusy(null);
    }
  };

  const recoverSubmission = async (allowOpenAttemptContinuation: boolean) => {
    if (!attempt || !pendingSubmission.current) return;
    const pending = pendingSubmission.current;
    const saved = await getQuizAttempt(token(), attempt.id);
    if (saved.status === "submitted") {
      showAttemptResult(saved);
      setRetryableSubmit(false);
      setStatusCheckOnly(false);
      return;
    }
    if (!allowOpenAttemptContinuation) {
      setStatusCheckOnly(false);
      setRetryableSubmit(pending.resumeAllowed);
      setErrorMessage(pending.resumeAllowed
        ? "Deneme hâlâ açık. Kayıtlı yanıtlar doğrulandıktan sonra aynı gönderim kimliğiyle güvenle devam edebilirsin."
        : "Deneme hâlâ açık. Çakışma nedeniyle yanıtlar tekrar gönderilmedi.");
      return;
    }
    const savedAnswers = new Map(saved.answers.map((answer) => [answer.question_id, answer.selected_option_id]));
    const alreadySaved = pending.answers.every((answer) => savedAnswers.get(answer.question_id) === answer.selected_option_id);
    if (!alreadySaved) await saveQuizAnswers(token(), saved.id, pending.answers);
    const recovered = await submitQuizAttempt(token(), saved.id, pending.requestId);
    showAttemptResult(recovered);
      if (quiz) await refreshAttemptHistory(quiz);
    setRetryableSubmit(false);
    setStatusCheckOnly(false);
  };

  const submitAttempt = async () => {
    if (!attempt || busy) return;
    setBusy("submit");
    setErrorMessage(null);
    setRetryableSubmit(false);
    setStatusCheckOnly(false);
    submissionRequestId.current ??= crypto.randomUUID();
    const selected = attempt.questions.map((question) => ({
      question_id: question.id,
      selected_option_id: answers[question.id]!,
    }));
    pendingSubmission.current = { requestId: submissionRequestId.current, answers: selected, resumeAllowed: false };
    try {
      await saveQuizAnswers(token(), attempt.id, selected);
      const graded = await submitQuizAttempt(token(), attempt.id, submissionRequestId.current);
      showAttemptResult(graded);
      if (quiz) await refreshAttemptHistory(quiz);
    } catch (error) {
      handleAuthError(error);
      const ambiguous = error instanceof ApiError && error.code === "network_error";
      const conflict = error instanceof ApiError && error.status === 409;
      if (ambiguous || conflict) {
        pendingSubmission.current.resumeAllowed = ambiguous;
        try {
          await recoverSubmission(ambiguous);
          if (ambiguous) setErrorMessage(null);
        } catch (recoveryError) {
          handleAuthError(recoveryError);
          setRetryableSubmit(true);
          setStatusCheckOnly(true);
          setErrorMessage("Gönderim sonucu doğrulanamadı. Güvenli devam için önce deneme durumu yeniden kontrol edilecek.");
        }
      } else {
        setErrorMessage(quizErrorText(error));
      }
    } finally {
      setBusy(null);
    }
  };

  const newQuiz = () => {
    setQuiz(null);
    setAttempt(null);
    setResult(null);
    setAnswers({});
    setErrorMessage(null);
    setRetryableGeneration(false);
    setRetryAt(null);
    generationRequest.current = null;
    attemptRequestId.current = null;
    submissionRequestId.current = null;
    pendingSubmission.current = null;
    setAttemptHistory([]);
    setScreen("form");
  };

  const completeAnswers = !!attempt && attempt.questions.every((question) => answers[question.id]);
  const canSubmit = screen === "attempt" && completeAnswers && busy === null;
  const currentWaitSeconds = retryAt === null ? 0 : waitSeconds;

  return (
    <main className="mx-auto w-full max-w-[840px] px-6 py-8 md:px-7">
      <div className="mb-6">
        <Notice>
          Bu quiz ders materyallerinden yapay zekâ ile hazırlanır ve yalnızca alıştırma amaçlıdır; resmi notunu etkilemez.
        </Notice>
      </div>

      {errorMessage && <div className="mb-5"><Notice icon="alert">{errorMessage}</Notice></div>}

      {screen === "form" && (
        <>
          <section className="rounded-xl border border-border bg-surface p-6 md:p-7">
            <p className="text-[13px] font-semibold text-accent">Ders kaynaklarından pratik quiz</p>
            <h2 className="mt-1 font-serif text-3xl font-medium">Konunu seç, kendini dene</h2>
            <p className="mt-2 max-w-[620px] text-sm text-ink-2">
              Sorular yalnızca bu dersin kaynaklarından hazırlanır. Yeterli kaynak bulunamazsa quiz oluşturulmaz.
            </p>
            <form
              className="mt-6 grid gap-5 sm:grid-cols-2"
              onSubmit={(event) => { event.preventDefault(); void generate(); }}
            >
              <label className="grid gap-2 text-sm font-semibold sm:col-span-2">
                Konu
                <input
                  aria-label="Konu"
                  required
                  minLength={2}
                  maxLength={200}
                  value={topic}
                  disabled={retryableGeneration}
                  onChange={(event) => setTopic(event.target.value)}
                  placeholder="Örn. SQL injection önleme"
                  className="h-11 rounded-lg border border-border bg-background px-3 font-normal"
                />
              </label>
              <label className="grid gap-2 text-sm font-semibold">
                Zorluk
                <select
                  aria-label="Zorluk"
                  value={difficulty}
                  disabled={retryableGeneration}
                  onChange={(event) => setDifficulty(event.target.value as PracticeDifficulty)}
                  className="h-11 rounded-lg border border-border bg-background px-3 font-normal"
                >
                  <option value="easy">Kolay</option>
                  <option value="medium">Orta</option>
                  <option value="hard">Zor</option>
                </select>
              </label>
              <label className="grid gap-2 text-sm font-semibold">
                Soru sayısı
                <select
                  aria-label="Soru sayısı"
                  value={questionCount}
                  disabled={retryableGeneration}
                  onChange={(event) => setQuestionCount(Number(event.target.value) as 5 | 10 | 20)}
                  className="h-11 rounded-lg border border-border bg-background px-3 font-normal"
                >
                  <option value={5}>5 soru</option>
                  <option value={10}>10 soru</option>
                  <option value={20}>20 soru</option>
                </select>
              </label>
              <div className="sm:col-span-2">
                <button
                  type="submit"
                  className={primaryButton}
                  disabled={busy !== null || retryableGeneration || topic.trim().length < 2}
                >
                  {busy === "generate" ? "Quiz hazırlanıyor…" : "Pratik quiz oluştur"}
                </button>
                {busy === "generate" && <p role="status" className="mt-3 text-sm text-muted">Ders kaynakları aranıyor ve sorular hazırlanıyor.</p>}
                {retryableGeneration && (
                  <div className="mt-3">
                    <button
                      type="button"
                      className={primaryButton}
                      disabled={busy !== null || currentWaitSeconds > 0}
                      onClick={() => void generate()}
                    >
                      {currentWaitSeconds > 0 ? `${currentWaitSeconds} sn sonra aynı isteği dene` : "Aynı isteği tekrar dene"}
                    </button>
                    <p className="mt-2 text-xs text-muted">Yeni bir üretim başlatılmaz; aynı istek kimliği kullanılır ve otomatik tekrar yapılmaz.</p>
                  </div>
                )}
              </div>
            </form>
          </section>

          <section className="mt-10">
            <div className="flex items-baseline justify-between gap-4">
              <div>
                <p className="text-[13px] font-semibold text-muted">Önceki alıştırmalar</p>
                <h2 className="mt-1 font-serif text-2xl font-medium">Quiz geçmişin</h2>
              </div>
              <button type="button" className="text-sm font-semibold text-accent hover:underline" onClick={() => void loadPrevious()}>
                Yenile
              </button>
            </div>
            {listError && <div className="mt-4"><Notice icon="alert">{listError}</Notice></div>}
            {items === null && !listError && <p role="status" className="mt-4 text-sm text-muted">Quiz geçmişi yükleniyor…</p>}
            {items?.length === 0 && <p className="mt-4 rounded-lg border border-border bg-surface p-4 text-sm text-muted">Henüz bir pratik quiz oluşturmadın.</p>}
            {items && items.length > 0 && (
              <ul className="mt-4 divide-y divide-border rounded-xl border border-border bg-surface px-4">
                {items.map((previous) => (
                  <li key={previous.id} className="flex flex-wrap items-center gap-3 py-4">
                    <div>
                      <p className="font-semibold">{previous.topic}</p>
                      <p className="mt-1 text-sm text-muted">
                        {previous.difficulty} · {previous.question_count} soru · {new Date(previous.created_at).toLocaleDateString("tr-TR")}
                      </p>
                    </div>
                    <button type="button" className="ml-auto text-sm font-semibold text-accent hover:underline" disabled={busy !== null} onClick={() => void openQuiz(previous)}>
                      {busy === "history" && quiz?.id === previous.id ? "Geçmiş yükleniyor…" : "Quizi aç"}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      {screen === "preview" && quiz && (
        <section>
          <div className="flex flex-wrap items-start gap-4">
            <div>
              <p className="text-[13px] font-semibold text-accent">Pratik quiz · {quiz.difficulty}</p>
              <h2 className="mt-1 font-serif text-3xl font-medium">{quiz.topic}</h2>
              <p className="mt-2 text-sm text-ink-2">{quiz.question_count} soru · resmi değerlendirmeye dahil değildir.</p>
            </div>
            <button type="button" className="ml-auto text-sm font-semibold text-accent hover:underline" onClick={newQuiz}>Quiz oluşturma alanına dön</button>
          </div>
          {historyError && <div className="mt-4"><Notice icon="alert">{historyError}</Notice></div>}
          {attemptHistory.length > 0 && <AttemptHistory items={attemptHistory} total={attemptHistoryTotal} busy={busy !== null} onSelect={(item) => void selectHistoryAttempt(item)} onLoadMore={() => void loadOlderAttempts(quiz, attemptHistoryOffset)} />}
          <QuestionList questions={quiz.questions} />
          <div className="mt-7 flex flex-wrap items-center gap-4 border-t border-border pt-5">
            <button type="button" className={primaryButton} disabled={busy !== null} onClick={() => void startAttempt()}>
              {busy === "start" ? "Quiz başlatılıyor…" : "Quize başla"}
            </button>
            {busy === "start" && <span role="status" className="text-sm text-muted">Deneme kaydediliyor…</span>}
          </div>
        </section>
      )}

      {screen === "attempt" && attempt && (
        <section>
          {attemptHistory.length > 0 && <AttemptHistory items={attemptHistory} total={attemptHistoryTotal} busy={busy !== null} onSelect={(item) => void selectHistoryAttempt(item)} onLoadMore={() => quiz && void loadOlderAttempts(quiz, attemptHistoryOffset)} />}
          <p className="text-[13px] font-semibold text-accent">Pratik quiz · {attempt.questions.length} soru</p>
          <h2 className="mt-1 font-serif text-3xl font-medium">Cevaplarını seç</h2>
          <p className="mt-2 text-sm text-ink-2">Doğru yanıtlar ve açıklamalar değerlendirme tamamlanana kadar gösterilmez.</p>
          <div className="mt-6 space-y-5">
            {attempt.questions.map((question) => (
              <fieldset key={question.id} className="rounded-xl border border-border bg-surface p-5">
                <legend className="px-1 text-sm font-semibold text-muted">Soru {question.position}</legend>
                <p className="font-serif text-xl font-medium">{question.prompt}</p>
                <div className="mt-4 space-y-2">
                  {question.options.map((option, index) => (
                    <label key={option.id} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${answers[question.id] === option.id ? "border-accent bg-accent-soft" : "border-border hover:border-border-strong"}`}>
                      <input
                        type="radio"
                        name={`question-${question.id}`}
                        aria-label={`Soru ${question.position}, ${optionLabel(index)}: ${option.text}`}
                        value={option.id}
                        checked={answers[question.id] === option.id}
                        onChange={() => setAnswers((current) => ({ ...current, [question.id]: option.id }))}
                        disabled={busy !== null || retryableSubmit}
                        className="mt-1 accent-accent"
                      />
                      <span><span className="mr-2 font-semibold">{optionLabel(index)}.</span>{option.text}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
            ))}
          </div>
          <div className="mt-7 flex flex-wrap items-center gap-4 border-t border-border pt-5">
            <button type="button" className={primaryButton} disabled={!canSubmit} onClick={() => void submitAttempt()}>
              {busy === "submit" ? "Yanıtlar değerlendiriliyor…" : "Yanıtları gönder ve puanla"}
            </button>
            {busy === "submit" && <span role="status" className="text-sm text-muted">Sonuç kaydediliyor…</span>}
            {!completeAnswers && <span className="text-sm text-muted">Devam etmek için tüm soruları yanıtla.</span>}
            {retryableSubmit && <button type="button" className="text-sm font-semibold text-accent hover:underline" disabled={busy !== null} onClick={() => {
              if (!attempt || !pendingSubmission.current) return;
              setBusy("submit");
              setErrorMessage(null);
              void recoverSubmission(pendingSubmission.current?.resumeAllowed === true && !statusCheckOnly).catch((error) => {
                handleAuthError(error);
                setErrorMessage("Deneme durumu alınamadı. Hiçbir yanıt tekrar gönderilmedi.");
              }).finally(() => setBusy(null));
            }}>{statusCheckOnly ? "Önce deneme durumunu kontrol et" : "Aynı gönderimi güvenle tamamla"}</button>}
          </div>
        </section>
      )}

      {screen === "result" && result && (
        <section>
          <p className="text-[13px] font-semibold text-accent">Pratik quiz tamamlandı</p>
          <h2 className="mt-1 font-serif text-3xl font-medium">Sonucun</h2>
          {result.score_points !== null && result.max_points !== null && (
            <p className="mt-4 font-serif text-5xl font-medium">{result.score_points} / {result.max_points}</p>
          )}
          {result.score_percent !== null && <p className="mt-2 text-ink-2">Başarı: %{Number(result.score_percent).toLocaleString("tr-TR")}</p>}
          {(() => {
            const classified = result.answers.filter((answer) => answer.is_correct !== null && answer.is_correct !== undefined);
            return classified.length > 0 ? <p className="mt-1 text-sm text-ink-2">Doğru: {classified.filter((answer) => answer.is_correct).length} · Yanlış: {classified.filter((answer) => !answer.is_correct).length}</p> : null;
          })()}
          <p className="mt-2 text-sm text-muted">Bu sonuç pratik çalışmandır; resmi ders notuna eklenmez.</p>
          {attemptHistory.length > 0 && <AttemptHistory items={attemptHistory} total={attemptHistoryTotal} busy={busy !== null} onSelect={(item) => void selectHistoryAttempt(item)} onLoadMore={() => quiz && void loadOlderAttempts(quiz, attemptHistoryOffset)} />}
          <ul className="mt-6 space-y-4">
            {result.questions.map((question) => {
              const answer = result.answers.find((item) => item.question_id === question.id);
              const correctOption = answer?.correct_option_id
                ? question.options.find((option) => option.id === answer.correct_option_id)
                : null;
              return (
                <li key={question.id} className="rounded-xl border border-border bg-surface p-5">
                  <p className="text-xs font-semibold text-muted">Soru {question.position}</p>
                  <h3 className="mt-1 font-serif text-xl font-medium">{question.prompt}</h3>
                  {answer?.selected_option_id && <p className="mt-2 text-sm">Seçtiğin yanıt: {question.options.find((option) => option.id === answer.selected_option_id)?.text ?? "Seçilen seçenek"}</p>}
                  {answer?.is_correct !== null && answer?.is_correct !== undefined && (
                    <p className="mt-3 text-sm font-semibold">{answer.is_correct ? "Doğru yanıt" : "Yanlış yanıt"}</p>
                  )}
                  {correctOption && <p className="mt-1 text-sm">Doğru seçenek: {correctOption.text}</p>}
                  {answer?.explanation && <p className="mt-2 text-sm text-ink-2">{answer.explanation}</p>}
                  {question.sources.length > 0 && (
                    <p className="mt-3 text-xs text-muted">
                      Kaynak: {question.sources.map((source) => `${source.title}${source.page ? `, s. ${source.page}` : ""}`).join(" · ")}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
          <button type="button" className={`${primaryButton} mt-7`} onClick={newQuiz}>Başka quiz oluştur</button>
        </section>
      )}
    </main>
  );
}

function AttemptHistory({ items, total, busy, onSelect, onLoadMore }: {
  items: PracticeAttemptSummary[];
  total: number;
  busy: boolean;
  onSelect: (item: PracticeAttemptSummary) => void;
  onLoadMore: () => void;
}) {
  if (!items.length) return null;
  return <section aria-label="Deneme geçmişi" className="my-5 rounded-lg border border-border bg-surface p-4">
    <h3 className="font-semibold">Deneme geçmişin</h3>
    <ol className="mt-2 space-y-2">
      {items.map((item, index) => <li key={item.id} className="flex flex-wrap items-center gap-3 text-sm">
        <span>{item.status === "submitted" ? `Deneme ${index + 1} · ${item.score_points ?? 0}/${item.max_points ?? 0} · ${item.score_percent ?? 0}%` : `Deneme ${index + 1} · Devam ediyor`}</span>
        <button type="button" className="ml-auto font-semibold text-accent hover:underline" disabled={busy} onClick={() => onSelect(item)}>{item.status === "submitted" ? "Sonucu aç" : "Denemeye dön"}</button>
      </li>)}
    </ol>
    {items.length < total && <button type="button" className="mt-3 text-sm font-semibold text-accent hover:underline" disabled={busy} onClick={onLoadMore}>Önceki denemeleri yükle</button>}
  </section>;
}

function QuestionList({ questions }: { questions: PracticeQuiz["questions"] }) {
  return (
    <ol className="mt-6 space-y-4">
      {questions.map((question) => (
        <li key={question.id} className="rounded-xl border border-border bg-surface p-5">
          <p className="text-xs font-semibold text-muted">Soru {question.position} · {question.topic}</p>
          <h3 className="mt-1 font-serif text-xl font-medium">{question.prompt}</h3>
          <ul className="mt-3 space-y-2 text-sm text-ink-2">
            {question.options.map((option, index) => <li key={option.id}><span className="mr-2 font-semibold">{optionLabel(index)}.</span>{option.text}</li>)}
          </ul>
          {question.sources.length > 0 && (
            <p className="mt-3 text-xs text-muted">
              Kaynak: {question.sources.map((source) => `${source.title}${source.page ? `, s. ${source.page}` : ""}`).join(" · ")}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}
