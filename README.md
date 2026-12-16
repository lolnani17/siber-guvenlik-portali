# Siber Güvenlik Öğrenme Portalı

> **Akademik Araştırma Prototipi (v1.0.0)** — Bu depo, akademik kaynak kodu paylaşımı, atıf ve deneysel yeniden üretilebilirlik amacıyla yayımlanan yerel bir araştırma prototipidir. **Üretim (production) dağıtımı doğrulanmamıştır; internete doğrudan açılmamalıdır.** Güvenlik sınırları ve geçici risk kabulü için [`SECURITY.md`](SECURITY.md) dosyasına bakın.

FastAPI tabanlı modüler monolit backend, Next.js frontend, PostgreSQL + `pgvector` veritabanı ve ayrı veritabanı kullanan Keycloak OIDC kimlik altyapısından oluşur.

## Doğrulanmış v1.0.0 Yapılandırması ve Yetenekler

- **Yerel RAG Tutor & Embedding:** Yerel Ollama üzerinde `qwen2.5:3b` (Tutor LLM) ve `bge-m3` (1024 boyutlu çok dilli embedding) ile ders kapsamına izole (`course_id`) hibrit arama ve kaynaklı yanıt üretimi.
- **Gemini API ile AI Practice Quiz:** Yapılandırılmış JSON şeması ve 3000 token bütçesiyle (`LLM_MAX_OUTPUT_TOKENS=3000`) ders kaynaklarından çoktan seçmeli alıştırma soruları üretimi.
  - **Quiz Kaynak Doğrulaması:** Üretilen her soru, getirilen ders parçaları (`chunk_id`) ve birebir kanıt alıntılarıyla (`evidence_quote`) doğrulanır. Yeterli kanıt bulunamadığında model sahte soru üretmek yerine `422 insufficient_course_material` döndürür; geçersiz JSON/şema/alıntı durumları `502` ile reddedilir.
  - **API Kota Sınırlamaları:** Gemini API (özellikle ücretsiz katman) dakika/günlük istek (RPM/RPD) kotalarına tabidir. Kota aşımında backend `503 provider_rate_limited` ve `Retry-After` başlığı döndürür; otomatik olarak başka bir ücretli/bulut modele geçmez.
- **Yerel Dijital İkiz (XTTS-v2 + SadTalker):** Öğretmenin açık izni (fail-closed `consent` doğrulaması, `course_id` ve `teacher_user_id` eşleşmesi) koşuluyla yerel GPU üzerinde `XTTS-v2` ses sentezi ve `SadTalker` konuşan avatar videosu üretir.
  - **Gerçek Zamanlı Değildir:** Dijital ikiz üretimi çevrimdışı/asenkron çalışır; 8 GB VRAM ortamında `XTTS-v2` ve `SadTalker` modelleri bellek sınırı nedeniyle ardışık yürütülür.
- **Kimlik Doğrulama, Yetkilendirme ve Ödev Akışı:** Keycloak Authorization Code + PKCE (`S256`), `RS256` JWT doğrulaması, rol/ders sahipliği kontrolleri, ödev yayınlama, teslim ve öğretmen onaylı puanlama.

## Bilinen Güvenlik ve Değerlendirme Sınırlamaları

- **Üretim Ortamı Doğrulanmamıştır:** `infra/docker-compose.yml` içindeki Keycloak `start-dev`, `KC_HTTP_ENABLED=true` ve `*_dev_password` ayarları yalnızca yerel loopback (`127.0.0.1` / `localhost`) geliştirme ve tek kullanıcılı akademik değerlendirme içindir.
- **Bağımlılık Kısıtları:** `backend/requirements.lock` içindeki `filelock==3.32.7` (`litellm==1.108.1` sürüm kısıtı nedeniyle) ve geliştirme araçları (`pytest==8.4.2`, frontend dev-only `npm audit` moderate bulguları) için yerel araştırma kapsamlı geçici risk kabulü [`SECURITY.md`](SECURITY.md) dosyasında kayıt altına alınmıştır.
- **Değerlendirme Sınırları:** PDF metin çıkarım kalitesi, kaynak yoğunluğu ve Gemini API kotaları konu bazlı quiz üretim başarısını etkileyebilir. Gerçek öğrenci kişisel verileri kurum onayı olmadan bulut LLM API'lerine gönderilmemelidir.

## Release Dışında Tutulan Materyaller

Aşağıdaki varlıklar bu public depoda ve Zenodo/GitHub release arşivlerinde **yer almaz**:

- Gerçek öğretmenin fotoğrafı, referans ses kayıtları ve üretilen `.wav` / `.mp4` dijital ikiz çıktıları.
- İmzalı izin belgeleri ve yerel `consent` JSON kayıtları (`voice-data/`, `twin-data/`).
- Telifli veya kuruma özel ders PDF'leri ve sunumları.
- `.env`, `.env.demo`, `.env.e2e` ortam dosyaları, API anahtarları ve veritabanı dump'ları.
- Önceden eğitilmiş model ağırlıkları ve checkpoint dosyaları (`backend/models/`, Ollama/XTTS/SadTalker ağırlıkları).

## Lisans, Üçüncü Taraf Bildirimleri ve Atıf

- **Proje Lisansı:** [`LICENSE`](LICENSE) (**GNU AGPL-3.0** — `PyMuPDF` AGPL-3.0 bağımlılığıyla tam uyumlu).
- **Üçüncü Taraf Lisanslar & Model Kısıtları:** [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) ve [`third_party_license_audit.md`](third_party_license_audit.md) (`XTTS-v2`, `Qwen2.5-3B` ve `SadTalker`/`GFPGAN` ağırlıkları ticari olmayan araştırma lisanslarına tabidir).
- **Güvenlik Politikası:** [`SECURITY.md`](SECURITY.md)
- **Atıf (Citation):** [`CITATION.cff`](CITATION.cff)
- **v1.0.0 Release Notları:** [`docs/RELEASE_NOTES_v1.0.0.md`](docs/RELEASE_NOTES_v1.0.0.md)

## Gereksinimler

- Python 3.12
- Node.js 20+ (frontend için)
- Docker Desktop (Docker Compose v2)
- Ollama (`bge-m3` embedding modeli ve yerel Tutor için `qwen2.5:3b` veya `gemma3:4b`)
- *(İsteğe bağlı)* Gemini API anahtarı (Quiz üretimi için) ve CUDA destekli GPU (yerel XTTS-v2 + SadTalker dijital ikiz için)

## Windows PowerShell ile çalıştırma

Repo kökünde:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# .env içindeki KC_BOOTSTRAP_ADMIN_PASSWORD ve KEYCLOAK_DB_PASSWORD değerlerini yerel parolalarla doldurun.
docker compose --env-file .env -f infra/docker-compose.yml up -d
docker compose --env-file .env -f infra/docker-compose.yml ps
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/Activate.ps1
python -m pip install --upgrade pip
python -m pip install --require-hashes -r .\backend\requirements.lock
python -m pip install --no-deps -e ".\backend"
Set-Location backend
alembic upgrade head
uvicorn app.main:app --reload
```

Backend bağımlılıkları `backend/requirements.lock` içindeki sürüm ve SHA-256
hash'leriyle kurulur. `--require-hashes` eksik veya eşleşmeyen hash'lerde
kurulumu durdurur; proje editable kurulumu `--no-deps` ile yapıldığı için
bağımlılık çözümlemesi kilidi sessizce değiştiremez. Kilidi Python 3.12 ile
yenilemek için backend klasöründe şu komutu çalıştırın ve değişen
bağımlılıkları gözden geçirin:

```powershell
uv pip compile pyproject.toml --extra dev --generate-hashes --python-version 3.12 --universal -o requirements.lock
```

### İsteğe bağlı ses bağımlılıkları (PR #31 sonrası)

Whisper/Piper ses paketleri ve Python `av` kütüphanesi standart backend
kurulumunun parçası değildir. PR #31'deki `[voice]` extra'sı `main`'e
alındıktan sonra, ses kullanacak ortamlar için ayrı ve hash'li bir tam kilit
üretin; bu kilit standart kilidin yerine geçer:

```powershell
Set-Location backend
uv pip compile pyproject.toml --extra dev --extra voice --generate-hashes --python-version 3.12 --universal -o requirements-voice.lock
python -m pip install --require-hashes -r requirements-voice.lock
python -m pip install --no-deps -e ".[dev,voice]"
```

Bu strateji `faster-whisper`, `piper-tts` ve Python `av` paketlerinin
sürümlerini/hash'lerini ayrı kilitte sabitler. Linux, Windows ve Docker hedefi
ayrı ayrı doğrulanmalıdır; `av` için uyumlu wheel yoksa kaynak derlemesinin
FFmpeg geliştirme kütüphaneleri platform imajında ayrıca sabitlenmelidir.
Piper ses modelleri büyük ikili dosyalardır: yerel
`backend/models/piper/` dizinine indirin; bu dizin Git
tarafından yok sayılır ve modeller depoya eklenmez. Ses extra'sı main'e
alınmadan bu komutlar çalıştırılmamalıdır.

API `http://127.0.0.1:8000` adresinde açılır. Sağlık uçları:

- `GET http://127.0.0.1:8000/api/v1/health`
- `GET http://127.0.0.1:8000/api/v1/health/db`
- Swagger UI: `http://127.0.0.1:8000/docs`

### Keycloak (yerel geliştirme)

- Admin Console: `http://localhost:8080/admin/`
- Giriş: `.env` içindeki `KC_BOOTSTRAP_ADMIN_USERNAME` ve `KC_BOOTSTRAP_ADMIN_PASSWORD` değerleri.
- Realm: `siber-portal`
- Portal DB'sinden bağımsız Keycloak veritabanı: `KEYCLOAK_DB_NAME` (varsayılan `keycloak`), sahibi `KEYCLOAK_DB_USER`.
- PostgreSQL `postgres_data` volume'u korunur. `keycloak-db-setup` servisi her `up` sırasında eksik Keycloak rolü/veritabanını idempotent biçimde hazırlar; mevcut portal veritabanına dokunmaz. Compose dosyasını değiştirdikten sonra `docker compose --env-file .env -f infra/docker-compose.yml up -d` yeterlidir.
- Keycloak imajı `quay.io/keycloak/keycloak:26.3.3` sürümüne sabitlenmiştir ve `start-dev` + `KC_HTTP_ENABLED=true` ayarları ile **yalnızca yerel loopback geliştirme içindir**; `infra/docker-compose.yml`, `backend/app/core/config.py` ve `backend/alembic.ini` içindeki `*_dev_password` varsayılanları da yalnızca yerel geliştirme amaçlıdır. Üretim/internete açık dağıtımlarda Keycloak üretim modu (`start`), zorunlu TLS/HTTPS ve benzersiz ortam parolaları kullanılmalıdır.

Realm kaynağı [`infra/keycloak/realm-siber-portal.json`](infra/keycloak/realm-siber-portal.json) dosyasıdır. Keycloak bu dosyayı realm henüz yokken başlangıçta içe aktarır. Keycloak var olan bir `siber-portal` realm'ini otomatik olarak dosyayla birleştirmez; realm ayarlarında elle yapılan değişiklikler korunur. Temiz kurulumda yalnızca Keycloak'a ait DB'yi yedekleyip sıfırlayarak realm'i yeniden import edin. Portal DB'sini veya Compose volume'unu silmeyin ve `docker compose down -v` kullanmayın.

Realm istemcileri ve OIDC sözleşmesi:

- `portal-web`: Next.js tarayıcı istemcisi, public client; Authorization Code + PKCE (`S256`), redirect URI'leri yerel `localhost:3000` ve `127.0.0.1:3000` adresleriyle sınırlıdır.
- `portal-api`: FastAPI için bearer-only resource/audience istemcisi. Web istemcisinin access token'ına `portal-api` audience mapper'ı `aud` claim'ini ekler.
- Realm rolleri: `student`, `teacher`, `admin`.

Yerel PKCE smoke testinde kullanılan `test_student` ve `test_teacher`
hesaplarını hazırlamak için `.env` dosyasına yalnızca yerel geliştirmede
kullanılan `DEMO_USER_PASSWORD` değerini ekleyin; `.env.example` yalnızca bir
yer tutucu içerir. Keycloak hazır olduktan sonra repo kökünden
`sh infra/keycloak/seed-demo-users.sh` çalıştırın. Seed işlemi yalnızca
eksik hesapları oluşturur. Var olan hesapların kullanıcı adı, etkinlik durumu,
profil kimliği veya rollerinden biri beklenen değerlerle uyuşmazsa işlem hata
verir ve o hesabı değiştirmez. Var olan hesapların parolası hiçbir zaman
sıfırlanmaz; mevcut roller silinmez veya değiştirilmez. Doğru eşleşen hesaplar
yalnızca doğrulanır.

Script, mevcut realm'de brute-force koruma ayarlarını günceller ve yalnızca
adı `portal-api audience` olan, `portal-api` istemcisini hedefleyen mapper'ın
`access.token.claim=true` ve `id.token.claim=false` değerlerini doğrular veya
düzeltir. Başka audience mapper'larına dokunmaz. Admin parolası ve demo parolası
argv/loglara yazılmaz; Admin REST access token yalnızca süreç belleğinde tutulur
ve kcadm kalıcı token yapılandırması kullanılmaz. Demo parolası sadece yeni
oluşturulan hesaplara yazılır. Script mevcut hesapların parolasını doğrulamaz;
bu sebeple mevcut hesapla smoke login gerekiyorsa hesabın bilinen kimlik
bilgileri ayrıca kullanılmalıdır.

Enrollment API'si için mevcut realm'de ayrı bir `portal-enrollment-reader`
confidential client oluşturun ve **Service accounts roles** özelliğini açın.
Client'ın service-account kullanıcısına yalnızca `realm-management > view-users`
rolünü atayın. `manage-users`, `realm-admin` veya başka yönetim rolleri
gerekmiyor. Portal, kayıt hedefinin Keycloak `sub` değeri (Admin API user ID)
üzerinden kullanıcıyı okur, `enabled` durumunu ve
`role-mappings/realm/composite` ile etkin `student` realm rolünü doğrular.
API bu kontrollerden biri başarısızsa enrollment oluşturmaz; Keycloak
erişilemez/yetkisiz ise `503` döner.

Client kimliği ve secret'ını sadece repo kökündeki gitignore kapsamındaki
`.env` dosyasına ekleyin; değerleri paylaşmayın veya loglamayın:

```dotenv
KEYCLOAK_ADMIN_CLIENT_ID=portal-enrollment-reader
KEYCLOAK_ADMIN_CLIENT_SECRET=<yerel-client-secret>
```

`.env.example` yalnızca örnek yer tutucu içerir. Var olan realm'i silmeyin ya
da yeniden import etmeyin; client mevcut realm'e eklenir. Service-account
yetkisini Keycloak Admin API'de salt okunur iki GET çağrısıyla sınayın.
`view-users` bu çağrıları yetkilendirmiyorsa ilave rolü otomatik atamayın;
önce gerekli dar yetkiyi ayrıca değerlendirin.

Enrollment uçları:

- `POST /api/v1/courses/{course_id}/enrollments` — sahip öğretmen/admin, gövdede `student_user_id`.
- `GET /api/v1/courses/{course_id}/enrollments` — sahip öğretmen/admin; yalnızca öğrenci ID'si, görünen adı ve kayıt zamanı.
- `DELETE /api/v1/courses/{course_id}/enrollments/{student_user_id}` — sahip öğretmen/admin.

Öğrenci erişimi mevcut `GET /api/v1/courses/enrolled` ucundan devam eder.
Enrollment işlemleri mevcut `uq_enrollments_user_course` kısıtını kullanır;
şema değişikliği veya yeni migration gerekmez.

### FastAPI access-token doğrulaması

Backend ayarları `.env` içindeki `OIDC_ISSUER_URL` ve `OIDC_AUDIENCE` değerlerinden gelir (varsayılanlar sırasıyla `http://localhost:8080/realms/siber-portal` ve `portal-api`). API OIDC discovery belgesini issuer URL'sinden alır, discovery issuer'ını yapılandırmayla eşleştirir ve JWKS URI'sinin aynı origin'de olmasını şart koşar. JWT imza algoritması yalnızca `RS256` olarak izinlidir. İmza, `iss`, `aud` ve zorunlu `exp`, `iat`, `sub` claim'leri doğrulanır; varsa `nbf` de doğrulanır. Realm rolleri `realm_access.roles` alanından okunur. Geçersiz/eksik token `401`, geçerli fakat yetersiz rol `403`, OIDC/JWKS erişim sorunu `503` döndürür. Token'lar veya parolalar loglanmaz.

- `GET /api/v1/auth/me`: doğrulanmış kullanıcının `sub`, kullanıcı adı ve realm rollerini döndürür.
- `GET /api/v1/auth/teacher-only`: `teacher` realm rolünü gerektirir.
- `GET /api/v1/health` ve `GET /api/v1/health/db` herkese açık kalır.

Gerçek Keycloak token'larıyla yerel uçtan uca kontrol için ayrı [PKCE smoke test aracını](backend/scripts/keycloak_pkce_smoke.py) kullanın. Araç Authorization Code + PKCE (`S256`) ile `portal-web` istemcisinden giriş başlatır, `state` değerini denetler ve callback'i `http://127.0.0.1:3000/oidc/callback` üzerinde alır. Bu URI, mevcut `portal-web` redirect allowlist'indeki `http://127.0.0.1:3000/*` ile eşleşir. Port 3000 boş olmalıdır; test sırasında frontend dev server'ını durdurun. Parolayı yalnızca Keycloak'ın açtığı tarayıcı formuna girin. Araç token'ı yalnızca bellekte tutar; token, authorization code veya parola yazdırmaz ya da diske kaydetmez. Password grant kullanılmaz.

```powershell
Set-Location backend
python scripts/keycloak_pkce_smoke.py --role student
python scripts/keycloak_pkce_smoke.py --role teacher
```

Her komutta tarayıcı açılır. İlkinde Keycloak giriş ekranında `test_student`, ikincisinde `test_teacher` hesabıyla giriş yapın. `prompt=login` her çalıştırmada kullanıcı doğrulamasını zorlar. Başarılı koşuda araç imzası doğrulanmış access token'ın issuer, audience ve realm rolünü gösterir; sonra şu sonuçları bekler: öğrenci `/auth/me` → 200 ve `/auth/teacher-only` → 403; öğretmen her iki uçta → 200. Token değerini hiçbir yere kopyalamanız gerekmez.

Backend'i başka bir terminalde `uvicorn app.main:app --reload` ile çalıştırın. Ardından backend klasöründen birim testlerini de çalıştırabilirsiniz:

```powershell
python -m pytest
```

Test öğrencisi/öğretmeni oluşturmak için Admin Console'da `siber-portal` realm'ini seçin, **Users → Create new user** ile kullanıcıyı oluşturun. **Credentials** sekmesinden geçici parola belirleyip **Temporary** seçimini kapatın. **Role mapping → Assign role → Filter by realm roles** altında öğrenciye `student`, öğretmene `teacher` rolünü atayın. İsteğe bağlı e-posta/isim alanlarını geliştirme verisiyle doldurun.

Kurulum doğrulama:

```powershell
docker compose --env-file .env -f infra/docker-compose.yml ps
docker compose --env-file .env -f infra/docker-compose.yml logs --tail=100 keycloak-db-setup keycloak
Invoke-WebRequest http://localhost:8080/realms/siber-portal/.well-known/openid-configuration
```

Son komut başarılıysa realm'in OIDC discovery belgesi JSON olarak döner. İlk açılışta Keycloak'ın hazır olması bir dakika sürebilir.

Testleri backend klasöründen çalıştırın:

```powershell
python -m pytest
```

Yerel servisleri ve veriyi koruyarak durdurmak için repo kökünden `docker compose --env-file .env -f infra/docker-compose.yml down` kullanın. PostgreSQL volume'unu silmeyin.

`.env` yerel ayarlar içindir ve Git tarafından yok sayılır. `.env.example` yalnızca örnek/yer tutucu değerler içerir. Parolaları paylaşmayın veya commit etmeyin; bu `start-dev` kurulumu üretim ortamı için değildir.

### RAG tutor (Developer A)

`.env` içinde LLM sağlayıcısını seçin. Sağlayıcı yalnızca yapılandırmayla değişir, kod değişmez. Varsayılan: cevaplar Gemini'den, arama embedding'leri yerel `bge-m3`'ten; anahtar yoksa veya internet kesilirse cevaplar otomatik olarak yerel `gemma3:4b`'ye düşer (`LLM_FALLBACK_MODELS`).

| Sağlayıcı | `LLM_TUTOR_MODEL` | Not |
| --- | --- | --- |
| Gemini (varsayılan) | `gemini/gemini-3.5-flash` | Ücretsiz anahtar: https://aistudio.google.com/apikey → `LLM_API_KEY` |
| OpenAI | `openai/gpt-4o-mini` | `LLM_API_KEY` |
| Qwen (DashScope) | `dashscope/qwen-plus` | `LLM_API_KEY` |
| Yalnız yerel | `ollama_chat/gemma3:4b` | Anahtarsız; 8 GB RAM'de cevap 30–90 sn |

Embedding: `EMBEDDING_MODEL=ollama/bge-m3`, `EMBEDDING_API_BASE=http://localhost:11434` (`ollama pull bge-m3`). Ollama: `brew install ollama && brew services start ollama`.

`EMBEDDING_DIMENSIONS` 1024 kalmalıdır (`chunks.embedding` kolonu). Embedding modeli değişirse kaynakları yeniden ingest edin.

```powershell
Set-Location backend
alembic upgrade head
python scripts/ingest_pdf.py C:\yol\kitap.pdf --title "Kitap adı" --course-id <ders-uuid>
python scripts/ask.py "SQL injection nedir?" --course-id <ders-uuid> --show-sources
python scripts/run_eval.py evals/nist_tr.jsonl --course-id <ders-uuid>   # kendi setiniz için: evals/rag_eval.example.jsonl biçimi
```

Öğrenciler tutor'a B'nin API'si üzerinden ulaşır (`/api/v1/tutor/conversations`, [sözleşme](docs/contracts/tutor.md)). RAG sağlayıcısını açmak için `.env` içinde `TUTOR_PROVIDER_MODE=rag`; kaynaklar derse bağlı yüklenmelidir (`ingest_pdf.py ... --course-id <UUID>`). Prompt'lar `backend/app/llm/prompts/<görev>/v<n>.md` altında sürümlenir. Her LLM çağrısı model, prompt sürümü, token ve gecikme bilgisini loglar; mesaj içeriği ve anahtarlar loglanmaz.

### Gemini anahtarını bağlama

Her geliştirici kendi anahtarını kendi makinesine koyar. **Anahtar Git'e, mesaja, PR'a ya da ekran görüntüsüne girmez.** Sızdığından şüphelenirseniz https://aistudio.google.com/apikey adresinden silip yenisini alın.

1. https://aistudio.google.com/apikey adresinden ücretsiz anahtar alın.
2. Anahtarı geliştirme için repo kökündeki `.env` dosyasına, sınıf demosu için `.env.demo` dosyasına yazın: `LLM_API_KEY=...`. İki dosya da Git'te yok sayılır.
3. Bağlantıyı deneyin. Komut her modeli küçük bir istekle dener ve yalnız durum yazar; anahtarı ya da sağlayıcının hata metnini göstermez:

   ```sh
   cd backend
   .venv/bin/python scripts/check_llm.py                       # .env
   .venv/bin/python scripts/check_llm.py --env-file ../.env.demo
   ```

   Windows'ta `.venv\Scripts\python scripts\check_llm.py`. Birincil model "çalışıyor" değilse komut 1 ile çıkar ve sebebi yazar: anahtar geçersiz, kota dolu, model bulunamadı ya da ulaşılamıyor. Yerel `gemma3:4b` ilk çağrıda belleğe yüklendiği için 8 GB RAM'de 15-60 sn sürebilir.

Ücretsiz katmanda `gemini-3.5-flash` günde yaklaşık 20 istekle sınırlı; dolunca cevaplar `flash-lite`'tan gelir. Gerçek öğrenci verisi göndermeden önce kurumun KVKK onayı gerekir.

### Sesli ikiz (aşama 3a, genel sesle)

Öğrenci sorusunu sesle sorabilir, cevabı dinleyebilir. İki model de yerelde çalışır; öğrencinin sesi dışarı gitmez.

```sh
cd backend && pip install -e ".[voice]"     # faster-whisper (konuşma → yazı), piper (yazı → konuşma)
python -m piper.download_voices tr_TR-dfki-medium --download-dir models/piper
# .env: VOICE_STT_PROVIDER=faster-whisper  VOICE_TTS_PROVIDER=piper
```

`pip install -e ".[voice]"` hızlı, isteğe bağlı kurulumdur; `pyproject.toml` içindeki sürüm aralıklarını kullanır ve hash doğrulaması yapmaz. Tekrarlanabilir/hash doğrulamalı kurulum için yukarıdaki `requirements-voice.lock` yönergelerini izleyin. Bu lockfile şu anda depoda bulunmuyor.

Whisper `small` modeli ilk kullanımda indirilir (~460 MB). Bu ses **Hoca'nın sesi değildir**; arayüz her cevabın yanında bunu yazar. Hoca'nın yazılı rızası ve kayıtları geldiğinde aynı `TextToSpeech` portuna ses klonu bağlanır (ayrıntı: [docs/decisions.md](docs/decisions.md) K19).

Testleri backend klasöründen çalıştırın:

```powershell
python -m pytest
```

Yerel servisleri ve veriyi koruyarak durdurmak için repo kökünden `docker compose --env-file .env -f infra/docker-compose.yml down` kullanın. PostgreSQL volume'unu silmeyin.

`.env` yerel ayarlar içindir ve Git tarafından yok sayılır. `.env.example` yalnızca örnek/yer tutucu değerler içerir. Parolaları paylaşmayın veya commit etmeyin; bu `start-dev` kurulumu üretim ortamı için değildir.

Arama kapsamı kapalıdır: bir ders yalnız kendi belgelerini görür; `--course-id` verilmezse yalnız derse bağlı olmayan belgelerde aranır, öğrenciler bu belgelere hiç ulaşamaz.

## Bağımlılıkları güncellemek

`backend/requirements.lock` her paketin tam sürümünü ve hash'ini sabitler; kurulum `--require-hashes` ile yapılır, böylece her makinede aynı ve doğrulanmış paketler kurulur. `pyproject.toml` değişince kilidi yeniden üretin ve ikisini aynı PR'da gönderin:

```sh
cd backend
uv pip compile pyproject.toml --extra dev --generate-hashes --python-version 3.12 --universal -o requirements.lock
```

### Sınıf demosu (macOS / Linux)

```sh
cp demo.env.example .env.demo   # her yer tutucuyu değiştirin
DEMO_SOURCE_PDF=/yol/kitap.pdf sh scripts/demo.sh
```

Demo, geliştirme veritabanından ve Keycloak'tan ayrı, kendi Compose projesinde çalışır ([docs/demo-isolation.md](docs/demo-isolation.md)). Betik preflight'tan geçer, demo veritabanını ve Keycloak'ı açar, migration'ı yalnız doğrulanmış hedefte çalıştırır, `test_student` ve `test_teacher` hesaplarını ve demo dersini hazırlar, verilen kaynağı derse yükler, API ve web uygulamasını başlatır. Kontrol listesi: [docs/demo.md](docs/demo.md).
