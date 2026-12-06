"""Check that the configured LLM key and models answer, without ever printing the key.

    python scripts/check_llm.py                      # uses .env
    python scripts/check_llm.py --env-file ../.env.demo

Each model in the chain (LLM_TUTOR_MODEL, then LLM_FALLBACK_MODELS) gets one tiny request,
and the search embedding model one short text. Every result is a status word, never the
provider's message: Gemini can echo the request URL, and with it the key, in its errors.
Exit code 0 when the primary model answers, 1 otherwise.
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

PING = [{"role": "user", "content": "Sadece 'tamam' yaz."}]
STATUS_TEXT = {
    "ok": "çalışıyor",
    "no_key": "anahtar yok (LLM_API_KEY boş ya da yer tutucu)",
    "invalid_key": "anahtar geçersiz ya da bu modele yetkisi yok",
    "quota": "kota dolu ya da hız sınırı; bir süre sonra tekrar deneyin",
    "unreachable": "ulaşılamıyor (ağ, sunucu ya da yerel model kapalı)",
    "timeout": "süre içinde cevap vermedi (yerel model ilk yüklemede yavaştır; tekrar deneyin)",
    "model_missing": "model bulunamadı (adı yanlış ya da hesaba kapalı)",
    "unknown": "beklenmeyen hata",
}


def _placeholder(value: str | None) -> bool:
    return not value or value.strip().lower().startswith(("replace_with", "change_me", "example"))


def classify(exc: Exception) -> str:
    """A status word from the exception type only; its text is never shown."""
    import httpx
    import litellm

    chain = []
    current: BaseException | None = exc
    while current is not None and len(chain) < 10:
        chain.append(current)
        current = current.__cause__ or current.__context__
    if any(isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout, ConnectionRefusedError)) for e in chain):
        return "unreachable"
    if isinstance(exc, (litellm.AuthenticationError, litellm.PermissionDeniedError)):
        return "invalid_key"
    if isinstance(exc, litellm.RateLimitError):
        return "quota"
    if isinstance(exc, litellm.NotFoundError):
        return "model_missing"
    if isinstance(exc, litellm.BadRequestError):
        # Gemini answers an invalid key with 400 API_KEY_INVALID rather than 401.
        return "invalid_key"
    if isinstance(exc, (TimeoutError, litellm.Timeout)):
        return "timeout"
    if isinstance(exc, (litellm.APIConnectionError, litellm.ServiceUnavailableError,
                        litellm.InternalServerError)):
        return "unreachable"
    return "unknown"


async def check_model(model: str, settings) -> str:
    import litellm

    from app.llm.gateway import _attempts

    options = next((opts for name, opts in _attempts("tutor", settings) if name == model), None)
    if options is None:  # a cloud model the gateway skips because there is no usable key
        return "no_key"
    # The gateway's own per-model timeout: a local model may need a minute to load on 8 GB.
    options = {**options, "max_tokens": 16}
    options.pop("reasoning_effort", None)
    try:
        await litellm.acompletion(model=model, messages=PING, **options)
    except Exception as exc:  # noqa: BLE001 - classified, never printed
        return classify(exc)
    return "ok"


async def check_embedding(settings) -> str:
    from app.llm import gateway

    try:
        await gateway.embed(["bağlantı denemesi"], settings=settings)
    except gateway.LLMRateLimited:
        return "quota"
    except gateway.LLMError as exc:
        cause = exc.__cause__
        return classify(cause) if isinstance(cause, Exception) else "unreachable"
    return "ok"


async def run(settings) -> tuple[list[tuple[str, str, str]], bool]:
    rows = []
    models = [settings.llm_tutor_model, *settings.llm_fallback_models]
    for position, model in enumerate(models):
        role = "birincil" if position == 0 else f"yedek {position}"
        rows.append((role, model, await check_model(model, settings)))
    rows.append(("arama", settings.embedding_model, await check_embedding(settings)))
    return rows, rows[0][2] == "ok"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-file", type=Path, help="defaults to the repository .env")
    args = parser.parse_args()
    if args.env_file is not None:
        if not args.env_file.is_file():
            print(f"{args.env_file} bulunamadı.", file=sys.stderr)
            return 2
        # Read at import time by app.core.config, so it must be set before that import.
        os.environ["PORTAL_ENV_FILE"] = str(args.env_file.resolve())
    os.environ.setdefault("LITELLM_MODE", "PRODUCTION")  # do not load .env into the process
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    import litellm

    from app.core.config import Settings

    litellm.suppress_debug_info = True
    settings = Settings()
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
    print(f"LLM_API_KEY: {'ayarlı' if not _placeholder(key) else 'YOK'}")
    rows, primary_ok = asyncio.run(run(settings))
    for role, model, status in rows:
        print(f"{role:9} {model}: {STATUS_TEXT[status]}")
    if not primary_ok:
        print("Birincil model cevap vermiyor; README'deki 'Gemini anahtarını bağlama' adımlarına bakın.")
    return 0 if primary_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
