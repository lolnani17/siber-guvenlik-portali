// Shared HTTP client for the FastAPI backend. Every call goes to /api on this origin;
// next.config.ts proxies it to FastAPI, so the browser needs no CORS setup.

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly retryAfter: number | null = null,
    readonly pendingMessageId: string | null = null,
    readonly retryable = false,
  ) {
    super(`${status} ${code}`);
  }
}

const MESSAGES: Record<string, string> = {
  unauthorized: "Oturumun süresi doldu. Lütfen yeniden giriş yap.",
  network_error: "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene.",
  pending_timeout: "Cevap hâlâ hazırlanıyor. Biraz sonra tekrar dene.",
  student_role_required: "Tutor’u yalnızca öğrenci hesapları kullanabilir.",
  resource_not_found: "Bu sohbet bulunamadı ya da artık bu derse erişimin yok.",
  conversation_not_found: "Bu sohbet bulunamadı ya da artık bu derse erişimin yok.",
  course_not_found: "Bu ders bulunamadı ya da bu derse erişimin yok.",
  tutor_rate_limited: "Kullanım sınırına ulaştın. Biraz bekleyip tekrar dene.",
  idempotency_key_reused: "Bu istek farklı bir içerikle daha önce gönderilmiş.",
  tutor_provider_rate_limited: "Yapay zeka servisi şu an yoğun. Biraz sonra tekrar dene.",
  tutor_provider_unavailable: "AI sağlayıcısı henüz bağlı değil ya da şu an ulaşılamıyor. Biraz sonra tekrar dene.",
  provider_unavailable: "Yapay zeka servisine şu an ulaşılamıyor. Biraz sonra tekrar dene.",
  provider_rate_limited: "Yapay zeka servisi şu an yoğun. Biraz sonra tekrar dene.",
  tutor_provider_timeout: "Cevap çok uzun sürdü.",
  provider_timeout: "Cevap çok uzun sürdü. Soruyu tekrar gönderebilirsin.",
  tutor_provider_error: "Cevap üretilirken bir hata oldu.",
  provider_error: "Cevap üretilirken bir hata oldu. Soruyu tekrar gönderebilirsin.",
  validation_error: "Gönderilen bilgi geçersiz. Alanları kontrol edip tekrar dene.",
  // Course and enrollment errors carry no code, only their HTTP status.
  http_403: "Bu işlem için yetkin yok.",
  http_404: "Aradığın kayıt bulunamadı ya da erişimin yok.",
  http_422: "Gönderilen bilgi geçersiz. Alanları kontrol edip tekrar dene.",
  http_503: "Servis şu an yanıt vermiyor. Biraz sonra tekrar dene.",
};

export function errorText(code: string | null | undefined): string {
  return (code && MESSAGES[code]) || "Bir şeyler ters gitti. Biraz sonra tekrar dene.";
}

export function describeError(error: unknown): string {
  return errorText(error instanceof ApiError ? error.code : null);
}

export async function request<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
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
    let code = response.status === 401 ? "unauthorized" : `http_${response.status}`;
    let retryable = false;
    try {
      const problem: unknown = await response.json();
      if (problem && typeof problem === "object") {
        const body = problem as { code?: unknown; retryable?: unknown };
        if (typeof body.code === "string") code = body.code;
        retryable = body.retryable === true;
      }
    } catch {}
    const retry = Number(response.headers.get("Retry-After")) || null;
    throw new ApiError(response.status, code, retry, null, retryable);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
