# Siber Güvenlik Öğrenme Portalı — Ortak Handoff

> **Durum tarihi:** 6 Kasım 2026
> **Repo:** `lolnanil7/siber-guvenlik-portali`  
> **Ana dal:** `main`  
> **Son doğrulanan birleşim:** PR #24 — handover düzeltmeleri, merge commit `6f3ca14`
> **Belgenin amacı:** Developer A (RAG/AI), B (backend/entegrasyon) ve C (frontend) ile bunların Codex oturumları arasında güncel durum ve arayüz sözleşmelerini ortaklaştırmak.

**ÖNEMLİ:** Bu belge 6 Kasım 2026'ya kadar doğrulanmış Git geçmişi ve geliştirici devir kayıtlarından derlenmiştir. **Kod ve `docs/contracts/tutor.md` gerçek teknik doğruluk kaynağıdır.** Yeni bir işe başlamadan önce `main`'i çekin ve mevcut kodu kontrol edin. Codex oturumlarının birbirleriyle kendiliğinden iletişim kurduğu varsayılmamalıdır; iletişim GitHub PR'leri, yorumları, bu belge ve ekip görüşmeleri üzerinden yürür.

## 1. Ürün hedefi ve öncelik

İlk demo hedefi: **Bir öğrenci siteye Keycloak ile girer, yetkili olduğu dersi seçer, hocanın ders içeriğine dayanan AI Tutor'a soru sorar ve kaynaklı yanıt alır.** İlerleyen aşamada hocanın **açık izniyle** sesi ve konuşan avatarı eklenerek dijital ikiz üzerinden ders anlatılır.

- **Öncelik 1:** Gerçek giriş + ders erişimi + Tutor sohbeti + RAG/LLM yanıtı.
- **Öncelik 2:** Hocanın izinli ses sentezi ve konuşan avatarı (AI tarafından üretildiği açıkça belirtilir).
- **Sonraki aşama:** Haftalık quiz, öğrenci ölçümü/analitik ve ödev değerlendirme.
- Quiz, ilerleme yüzdeleri ve grafikler frontend'de **açıkça DEMO/MOCK** olarak kalabilir. API hatasında sessizce mock veriye dönülmez. Gerçek öğrenci sonucu gibi gösterilmez.
- İlk pilot yaklaşık **10 veya daha az öğrenci** içindir; gereksiz servis ve ölçekleme karmaşıklığı eklenmez.

## 2. Mimari: modüler monolit — değiştirmeyin

```text
Next.js frontend (Developer C)
        │  HTTPS/HTTP + Keycloak JWT
        ▼
Tek FastAPI backend (modüler monolit)
  ├── auth / users / courses / enrollments     [Developer B]
  ├── tutor_api: HTTP, sohbet kalıcılığı, yetki [Developer B]
  └── tutor / llm: RAG, retrieval, generation   [Developer A]
        │
        ▼
PostgreSQL 16 + pgvector (uygulama verileri)

Keycloak (OIDC) → kimlik, roller ve erişim token'ları
```

- Teknoloji: Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic, PostgreSQL + pgvector, Keycloak (OIDC/RS256/JWKS), Docker Compose ve Next.js/TypeScript.
- **Tek FastAPI uygulaması** içinde Python modülleri kullanın; A'nın RAG'i için ikinci backend veya mikroservis başlatmayın. Yeni mikroservis/gateway/Redis/Celery için ekip ve hoca onayı gerekir.
- Next.js'in ayrı frontend süreci, Keycloak'ın ayrı konteyner olması **backend'in modüler monolit olmasını bozmaz**.
- Yetki kararı frontend'den değil, doğrulanmış JWT ve PostgreSQL'deki sahiplik/kayıt ilişkilerinden gelir.

## 3. Tamamlanan geliştirmeler (`main` üzerinde)

| Aşama | Mevcut durum | Git durumu |
|---|---|---|
| M1 — Backend temeli | FastAPI, PostgreSQL/pgvector, SQLAlchemy, Alembic, health | Merged |
| M2 — Auth | Keycloak realm/roller, JWT, `/auth/me`, öğretmen yetkisi | PR #1 merged |
| M3.1 — Profiller | `users.keycloak_sub`, güvenli/idempotent profil, `GET /api/v1/me` | PR #2 merged |
| M3.2 — Dersler | `courses.owner_user_id`, ders oluşturma/listeleme/güncelleme | PR #3 merged |
| M3.3 — Kayıtlar | Öğrenci kayıt ekleme/listeleme/silme; Keycloak Admin API read-only rol kontrolü | PR #4 merged |
| M4.1 — Tutor API | Konuşmalar, mesaj geçmişi, yetki, idempotency, kota, provider arayüzü | **PR #5 merged** |

- Son geliştirici raporuna göre **75 backend testi geçti**, gerçek Keycloak öğrenci oturumu ve Tutor API smoke testleri yapıldı. Bu sayı bir CI garantisi değildir; PR açarken yeniden çalıştırın.
- Alembic zinciri: `0001_initial` → `0002_keycloak_sub` → `0003_course_owner` → `0004_tutor_conversations`.
- Yerel geliştirici `portal` DB'sinde `0004` uygulanmıştı. **Diğer geliştiricilerin veritabanlarında otomatik uygulanmış sayılmaz.**
- `tutor_conversations` ve `tutor_messages` tabloları vardır. Gerçek LLM/RAG **henüz bağlı değildir**; varsayılan provider yapılandırması yokken mesaj üretimi **503** döner. Sadece açık dev/test modunda mock kullanılabilir.
- İlk raporlar itibarıyla yerel `portal` DB'sinde 2 kullanıcı, 0 ders, 0 enrollment vardı; her geliştiricinin yerel verisi farklı olabilir.

## 4. Tek gerçek sözleşmeler ve dosya sınırları

İşe başlamadan sırayla okuyun:

1. `AGENTS.md` — proje/genel kodlama kuralları.
2. `docs/architecture.pdf` — onaylanan mimari; güncel öncelik farklılaşabilir.
3. `docs/Siber_Guvenlik_Portali_Ortak_Roadmap_v1.pdf` — eski kapsam/rol dağılımı; **AI Tutor önceliği için bu handoff'u dikkate alın**.
4. **`docs/contracts/tutor.md` — A'nın provider arayüzü ve C'nin HTTP/API davranışı için birincil entegrasyon sözleşmesi.**
5. İlgili modüllerde mevcut modeller, şemalar ve testler.

| Sorumlu | Başlıca sahip olunan alan | Diğerlerinin uyması gereken kural |
|---|---|---|
| **A — AI/RAG** | `backend/app/tutor/`, `backend/app/llm/` (gerçek klasörleri repo ile doğrula), retrieval, prompt, LLM, kaynaklar, sonra TTS/avatar | `tutor_api` HTTP şemasını/keycloak yetkisini yeniden yazma; mevcut `TutorProvider` portuna adapter bağla |
| **B — Backend** | `backend/app/auth/`, `users/`, `courses/`, `tutor_api/`, migration, API router, config, güvenlik, DB | A'nın RAG üretim koduna veya C'nin sayfalarına habersiz girme; ortak sözleşmeyi değiştirirken önceden haber ver |
| **C — Frontend** | Next.js/TypeScript, Keycloak PKCE akışı, ders/sohbet ekranları, UI mock'ları | Backend'e yalnızca HTTP API üzerinden eriş; DB'ye veya A'nın Python koduna doğrudan bağlanma |

**Sık çakışan dosyalar:** `backend/app/api/router.py`, `backend/app/core/config.py`, `backend/app/main.py`, `backend/pyproject.toml`, `.env.example`, `README.md`, `docs/contracts/tutor.md`, migration dizini. Bu dosyaları değiştirmeden önce PR/ekip üzerinden koordine edin. `handover.md` dosyasını herkes aynı anda düzenlemesin.

## 5. Mevcut HTTP API (kesin payload ve yanıt için koda/sözleşmeye bakın)

### Auth ve profil

- `GET /api/v1/health`, `GET /api/v1/health/db`
- `GET /api/v1/auth/me`, `GET /api/v1/auth/teacher-only`
- `GET /api/v1/me` — Keycloak `sub` ile ilişkili PostgreSQL portal profili.

### Ders ve kayıt

- `POST /api/v1/courses`
- `GET /api/v1/courses/managed`
- `GET /api/v1/courses/enrolled`
- `GET /api/v1/courses/{course_id}`
- `PATCH /api/v1/courses/{course_id}`
- `POST /api/v1/courses/{course_id}/enrollments`
- `GET /api/v1/courses/{course_id}/enrollments`
- `DELETE /api/v1/courses/{course_id}/enrollments/{student_user_id}`

### AI Tutor (M4.1)

- `POST /api/v1/tutor/conversations` — kayıtlı olduğu ders için sohbet açar.
- `GET /api/v1/tutor/conversations` — öğrencinin sohbetleri.
- `GET /api/v1/tutor/conversations/{conversation_id}` — sohbet bilgisi.
- `GET /api/v1/tutor/conversations/{conversation_id}/messages` — mesaj geçmişi.
- `POST /api/v1/tutor/conversations/{conversation_id}/messages` — mesajı gönderir, üretimi tetikler.

**Önemli çalışma kuralları:**

- `Authorization: Bearer <Keycloak access token>`; issuer/audience mevcut backend ayarlarıyla eşleşmeli (realm `siber-portal`, audience `portal-api`). Şifre/secret frontend'e verilmez.
- Tutor API ilk sürümde `student` rolü ve **aktif ders kaydı** gerektirir. Konuşmanın kullanıcısı ve course erişimi her istekte backend'de doğrulanır. Başkasının konuşması `404`.
- Tutor mesajında `client_request_id` tekrarları idempotent ele alınır. Önceki ile farklı içerik tekrarında `409` olabilir.
- Üretim asenkron olabilir: **`202 Accepted` ve polling** ile sonuç izlenir; sabit JSON/API sözleşmesini `docs/contracts/tutor.md` üzerinden kullanın. Gerçek provider yoksa `503` beklenir. Rate limit `429`, hatalarda `401/403/404/422/503/504` görülebilir.
- Ders kaynağı/atıf metadata'sı provider'dan gerçek olarak gelmelidir; sayfa/doküman/chunk ID uydurulmaz. `source_found=false` gerçek kaynak yok demektir.
- `is_mock=true` görünen dev/test yanıtı üretim yanıtı gibi sunulmaz. SSE, ses ve avatar henüz implement edilmiş değildir.

## 6. Developer A için teslim kriterleri — RAG sağlayıcısı

**Belge olmadan başlanabilir:** açık lisanslı örnek siber güvenlik PDF'i veya ekipçe hazırlanmış örnek ders notu ile ilk pipeline'ı kur; gerçek hocanın materyalleri gelince aynı ingest hattından geçir. Bu işlem sıfırdan model eğitimi/fine-tuning değildir.

1. Önce `docs/contracts/tutor.md` ve `backend/app/tutor_api/ports.py` dosyasını **birebir** oku; gerçek isimleri/imzaları koddan doğrula. B ile provider sözleşmesinde anlaş.
2. Metin çıkarma → chunk → embedding → **ders kapsamıyla filtrelenmiş** retrieval → LLM yanıtı → gerçek atıf metadata'sı. `pgvector` kullanımı için DB migration çakışmasını B ile koordine et.
3. **Asenkron `TutorProvider` uyumlu Python adapter** sağla. Ayrı HTTP sunucusu açma; aynı FastAPI işlemine dependency injection ile entegre edilebilir olsun.
4. Input: sunucu tarafından doğrulanmış `course_id`, mode, öğrenci mesajı, sınırlandırılmış konuşma geçmişi. Kullanıcıdan gelen rol/owner bilgisi yetki kabul edilmez.
5. Output: yanıt metni, gerçek kaynak metadata'sı, `source_found`, güvenli durum/hata türü. JSON şeması ve hata davranışı için mevcut sözleşmeye sadık kal.
6. Kaynak metni ve öğrenci girdisi **güvenilmeyen veri**; prompt injection'a karşı ayrı sistem talimatları ve kaynak sınırları kullanılmalı.
7. Anahtarlar yalnızca yerel `.env`/güvenli secrets mekanizmasında. Gerçek model olmadan üretim yanıtı taklit etme.
8. En az bir PDF ile soruya **kaynaklı gerçek cevap** gösteren otomatik + manuel test hazırla. Cevabın ders dışı belge sızdırmadığını sınamayı unutma.
9. Hocanın **açık izni olmadan** ses/görsel klonlama başlatma. Dijital ikiz ve ses için ayrı sonraki görev/PR aç.

**A'nın teslim paketi:** Çalışan RAG adapter'ı, nasıl çalıştırılacağı, gerekli env placeholder'ları, testler, örnek (gizli olmayan) soru/kaynak çıktısı ve PR. Kendi PR'sinde `tutor_api` sözleşmesini değiştirmek gerekiyorsa B ile önce kararlaştır.

## 7. Developer C için teslim kriterleri — Frontend

1. Next.js projesi kendi feature branch'inde olsun, mevcut `main`'in üzerine kurulsun. Önce projeyi başlatıp `npm`/`pnpm` komutlarını mevcut lockfile'a göre belirle.
2. `portal-web` üzerinden **Authorization Code + PKCE** ile giriş; API'ye **access token** gönder. `portal-api` audience, Keycloak issuer ve token expiry davranışı mevcut Keycloak ayarlarıyla uyumlu olsun.
3. Temel gerçek ekranlar: giriş/çıkış, `/api/v1/me`, öğrenci ders listesi, ders seçimi, Tutor sohbet oluşturma/geçmiş/mesaj gönderme. Teacher paneli mevcut course API'lerine bağlanabilir.
4. `202`/pending → ilgili mesajı polling ile izle; completed/failed/retry durumlarını doğru göster. 401, 403, 404, 429, 503, 504 için belirgin kullanıcı arayüzü oluştur.
5. **Quiz, analitik, öğrenci başarı grafikleri = mock/demo.** Mock veriler `mocks/` veya ayrı servis katmanında tutulmalı; canlı API hatasında otomatik sahte veri gösterme.
6. Henüz gerçek RAG yoksa sohbet alanında **"AI sağlayıcısı henüz bağlı değil"** göster; sahte profesör cevabı üretme.
7. Dijital ikiz alanı görsel placeholder olabilir; AI tarafından üretilmiş içerik etiketi ve hocanın izin şartı unutulmasın.
8. CORS origin'ler backend'in `CORS_ALLOWED_ORIGINS` ayarlarıyla eşleşmeli. Yerelde Next.js genellikle `localhost:3000`, FastAPI genellikle `localhost:8000`, Keycloak `localhost:8080`.
9. Eski **PKCE smoke helper** da localhost:3000 callback kullanabildiğinden Next.js dev server ile aynı anda aynı portu bağlamayın; test portunu değiştirin veya smoke testini ayrı çalıştırın.
10. README'de kurulum/çalıştırma/env placeholder'ları ve hangi sayfaların mock/gerçek olduğu açıklansın.

**C'nin teslim paketi:** Çalışan Next.js uygulaması, ekran görüntüleri/demolar, gerçek API ile denenmiş giriş ve profil/ders akışı, mock açıklaması, test/lint sonuçları, feature branch + PR. Backend dosyalarını habersiz değiştirme.

## 8. Yerel ortamı açma (Windows / PowerShell)

> Aşağıdakiler proje kökünde çalıştırılacak örnek komutlardır. **Önce README ve mevcut dosya yapısı kontrol edilmeli.** `.env.example`'ı kendi `.env`'in üzerine yazma; `.env` Git'e eklenmez.

```powershell
# Ana dalı güncelle:
git switch main
git fetch origin
git pull --ff-only origin main

# Kendi işin için yeni branch (örnek):
git switch -c feature/rag-provider

# Proje kökünden: PostgreSQL + Keycloak
docker compose --env-file .env -f infra/docker-compose.yml up -d
docker compose --env-file .env -f infra/docker-compose.yml ps

# Backend venv mevcutsa:
cd backend
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- Migration yalnızca doğru geliştirme veritabanı URL'si doğrulandıktan sonra çalıştırılmalı. Test yazmaları **izole test DB** üzerinde olmalı; testleri gerçek portal DB'ye yönlendirmeyin.
- **Asla** `docker compose down -v` çalıştırmayın; PostgreSQL volume silinebilir.
- Keycloak realm `siber-portal`; test roller `student`, `teacher`, `admin`. `portal-web`/`portal-api` client'ları ve audience mapper doğru kurulmuş olmalı.
- Enrollment yönetimi için `portal-enrollment-reader` confidential service client + `realm-management > view-users` salt okunur rolü gerekiyor. Bu client yerel Admin Console'da kurulmuştu; **yeni ortamda otomatik oluşmuş varsaymayın.** Secret sadece `.env` içinde, `.env.example` placeholder içerir.
- `TUTOR_PROVIDER_MODE=unconfigured` ise gerçek LLM yanıtı beklemeyin. Varsayılan `503` tasarlanmış davranıştır.
- Yeni bir geliştirici `.env`, Docker, PostgreSQL, Keycloak ve Alembic ayarlarını README ile kontrol ederek açmalı; gerçek secret'lar birbirine mesajla paylaşılmamalı.

## 9. Üç kişinin PR / merge protokolü

1. **Her geliştirme ayrı branch:** ör. `feature/rag-provider`, `feature/frontend`, `fix/tutor-integration`. **Doğrudan `main`'e push yapmayın.**
2. İşe başlarken `main`'i güncelleyin. Eski branch üzerinde çalışıyorsanız yeni `main` değişikliklerini uygun merge/rebase ile kendi branch'inize alın; worktree'deki kaydedilmemiş dosyaları önce koruyun.
3. Aynı dosyada farklı ekiplerin eşzamanlı değişiklik yapmasını önleyin. API/DB sözleşmesi değişiyorsa **önce A-B-C birlikte karara bağlasın**.
4. Commit'ten önce `git status`, `git diff --check`, secret kontrolü, ilgili unit/integration testleri, gerekli frontend lint/build kontrolleri.
5. GitHub'a **feature branch push** → `base: main`, `compare: feature/...` ile **Pull Request** açın. PR'ye değişiklik, migration/env, testler, ekran görüntüsü, açık riskler ve varsa contract farkını yazın.
6. Başka biri PR'nin **Files changed** bölümünü ve güvenlik etkilerini incelesin. GitHub `No conflicts` demesi kodun çalıştığını kanıtlamaz; otomatik test/check yoksa manuel test raporu şart.
7. **Squash and merge** tercih edilebilir. Merge sonrasında herkes `main`'i fetch/pull etsin, kendi DB migration'ını çalıştırsın. Geliştirme branch'ini ancak gerçekten merge edilmiş ve yerel değişiklikleri korunmuşsa silin.
8. Merge'den sonra yeni özellik geliştirmeden **ortak smoke test** yapın: login → profil → ders → enrollment → Tutor conversation → mesaj → gerçek provider cevap/kaynak.
9. Bir kişinin işi bittiğinde iletişimi **PR + bu handoff + kısa ekip mesajı** ile yapın; ayrı Codex agent'larının otomatik birbirine mesaj gönderdiği varsayılmasın.
10. **Handoff güncellemesi:** En son merge edilen işi yapan kişi güncellemeyi PR'ye dahil edebilir. Paralel PR çakışması varsa B koordinasyonuyla **ayrı küçük docs PR** açılır. `main`'deki handoff yalnızca gerçekten merge edilmiş işi "Tamamlandı" sayar.

### PR açıklaması şablonu

```markdown
## Scope / Owner
- Developer: A / B / C
- Feature branch:

## Changes
- ...

## Contract / integration impact
- API payload changes:
- TutorProvider changes:
- Migration / env changes:
- Frontend mock vs real:

## Verification
- Unit/integration tests:
- Keycloak/FastAPI/PostgreSQL smoke:
- Frontend build/lint:

## Security / data
- Secrets committed? No
- DB reset? No
- Course scope and user isolation checked?

## Open issues / follow-up
- ...
```

## 10. Bundan sonraki birleşim sırası ve ortak demo

1. **C frontend PR'si geldiğinde:** Backend'le sözleşme farklarını inceleyin, Keycloak login ve profil/gerçek ders ekranlarını bağlayın; quiz/analytics ekranları mock kalabilir.
2. **A RAG PR'si geldiğinde:** `TutorProvider` arayüzünü B'nin `tutor_api` modülüne dependency injection ile bağlayın; PDF ingest ve ders bazlı retrieval'ı doğrulayın.
3. **Birlikte test:** Öğretmen test dersi oluşturur → öğrenci kaydolur → Next.js giriş → ders seçimi → sohbet açma → soru → AI'dan gerçek cevap + gerçek kaynak → aynı sohbette takip sorusu.
4. **Dijital ikiz:** Önce izinli TTS, sonra konuşan avatar ve gecikme/streaming optimizasyonu. Bunlar metin tabanlı Tutor başarısından sonra ayrı aşamadır.
5. Quiz/öğrenci analitiği backend'i hoca önceliğine göre daha sonra yapılacak; **ilk demo için blocker değildir**.

## 11. Açık riskler ve kararlar

- **A'nın provider'ı henüz yok:** Gerçek yanıt ve atıf test edilemedi. Sahte cevapla “hazır” raporu verilmez.
- **C'nin frontend'i henüz birleştirilmedi:** API ve Keycloak auth uyumu ilk ortak testte doğrulanmalı.
- **Provider/HTTP contract uyumsuzluğu:** `docs/contracts/tutor.md` değiştirilirse A, B ve C onayı + versiyonlama gerekir.
- **Keycloak service account:** Yeni ortamda `portal-enrollment-reader`/`view-users` kurulumu kontrol edilmeli, yönetici parolası backend'e verilmemeli.
- **Veri gizliliği:** Dış LLM'e öğrenci adı/e-posta/tam profil gereksiz gönderilmemeli. Konuşmaların saklama/silme ve KVKK değerlendirmesi pilot öncesi netleştirilmeli.
- **Hocanın dijital ikizi:** Gerçek ses/görüntü için açık izin ve AI etiketi gerekir; ses/avatar üretimi henüz tamamlanmış değildir.
- **Doküman kapsamı:** RAG yalnızca yetkili dersin kaynaklarını aramalı; kaynak gösterimi asılsız olmamalı.

## 12. Sonraki geliştirici / Codex oturumu için kısa görev devir şablonu

Her tamamlanan işin sonunda bu bölümü güncelleyin veya PR yorumuna aynı formatı koyun:

```markdown
### Son handoff — YYYY-MM-DD / Developer A|B|C
- Branch ve PR:
- Son merge commit (varsa):
- Tamamlanan iş:
- Değişen modüller:
- API/provider sözleşmesi değişti mi?:
- Migration ve .env.example değişikliği?:
- Çalıştırılan testler ve sonuçları:
- Manuel smoke test:
- Mock kalan işlevler:
- Bilinen risk/hata:
- Sıradaki kişinin tam görevi:
- İhtiyaç duyulan onay veya dosya:
```

**Şu anki sıradaki hareket:** B yeni büyük backend özelliği başlatmak yerine C frontend entegrasyonuna ve A RAG adapter'ına destek verir. İlk somut başarı ölçütü **sitede giriş yapmış öğrencinin, yetkili ders bağlamında gerçek kaynaklı AI yanıtı almasıdır.**

### Handoff — 2026-11-05 / Developer B
- Branch ve PR: `codex/keycloak-demo-seed-hardening`, PR #7 (`feature/keycloak-demo-fixes -> main`) için yerel hazırlık; commit/push yapılmadı.
- Tamamlanan iş: demo kullanıcı seed işlemi mevcut hesaplara dokunmadan tekrar çalışacak şekilde güvenli hale getirildi; yalnızca `portal-api` access-token audience mapper'ı güncelleniyor; Admin REST tokenları bellekte tutuluyor.
- Değişen dosyalar: `infra/keycloak/seed-demo-users.sh`, `infra/keycloak/seed_demo_users.py`, `backend/tests/test_keycloak_demo_seed.py`, `.env.example`, `README.md`, `handover.md`.
- API/provider sözleşmesi: değişmedi. Yeni backend servisi eklenmedi.
- Migration ve env: migration yok; `.env.example` içine yalnızca `DEMO_USER_PASSWORD` yer tutucusu eklendi.
- Testler: odaklı seed testleri 8 geçti; backend paketi 30 geçti, 53 DB testi izole `COURSE_TEST_DATABASE_URL` bulunmadığı için atlandı; `bash -n` ve Keycloak 26.3.3 izole test realm'i doğrulandı.
- Manuel smoke: izole Keycloak'ta seeder iki kez çalıştırıldı; öğrenci ve öğretmen access token'larında `portal-api` audience/realm rolü, ID token'da audience bulunmaması ve FastAPI RS256/JWKS/issuer/audience doğrulaması geçti. Geliştirme realm'i/DB'si değiştirilmedi.
- Mock kalan işlevler: testlerde Keycloak Admin REST için in-memory sahte istemci kullanılır; gerçek Keycloak testi ayrıca izole konteynerde yapıldı.
- Bilinen risk: gerçek geliştirme Keycloak'ında mevcut hesap/mapper durumu bu iş kapsamında okunmadı veya değiştirilmedi; güncel `main` ile senkronizasyon ve GitHub CI hâlâ gerekli.
- Sıradaki kişinin tam görevi: bu branch'i güncel `origin/main` ile normal merge yöntemiyle senkronize edip yeni CI sonuçlarını doğrulamak.
- İhtiyaç duyulan onay veya dosya: PR #7 dalı için senkronizasyon, commit ve push öncesi Developer B onayı.
- 2026-11-05 ek doğrulama: İzole `pr7_test_codex_20261105_2de4a412` veritabanına yalnızca Alembic `head` uygulandı; tam backend paketi `82 passed, 1 failed, 0 skipped` verdi. Başarısız test `test_concurrent_idempotent_requests_call_provider_once`; tekrar tek başına da başarısız oldu. Test, provider timeout'u ile ilk bekleme süresini aynı `5` saniyeye ayarlıyor ve release olayını ancak bu bekleme sonrasında kuruyor; eşzamanlılıkta timeout yarışı oluşuyor. Odaklı Keycloak testleri tekrar `8 passed` verdi. Yalnızca marker'ı doğrulanmış geçici test veritabanı silindi; geliştirme veritabanı ve Docker volume'ları korunup kontrol edildi. Bu sonuçla sıfır başarısız hedefi karşılanmadı; PR merge-ready değildir.
- 2026-11-05 güncel-main doğrulaması: `c6b313a` `origin/main` atası olarak, fakat eski güvenlik worktree'sinin atası değil olarak doğrulandı. `origin/main` üzerindeki güncel concurrency testi ilk isteğin tamamlanmasını beklemek yerine provider girişini bekliyor. PR #7'nin merge-base sonrasındaki iki commit'inin değişiklikleri ve mevcut güvenlik düzeltmeleri ayrı detached `origin/main` worktree'sine uygulanıp çakışmasız doğrulandı; commit/merge yapılmadı. İzole PostgreSQL DB'de tüm backend paketi `84 passed, 0 failed, 0 skipped`; odaklı Keycloak paketi `8 passed`. İşaretli test DB'si temizlendi; kaynak güvenlik worktree'sinin staged değişiklikleri korundu. Eski worktree'deki 82/1 sonucu PR #11 düzeltmesi bulunmayan eski test koduna aitti; güncel-main doğrulaması başarılıdır.
- 2026-11-05 / Developer B entegrasyon adayı: `integration/keycloak-demo-security`, `origin/main` (`366c25b`) tabanlı. PR #7'nin iki benzersiz commit'inden gelen realm ve script değişiklikleri ile tekrar çalıştırılabilir seed güvenlik düzeltmeleri eklendi; mevcut hesap parolası/rolü değiştirilmiyor, uyuşmazlık hata verip hesabı koruyor. Değişen dosyalar: `.env.example`, `README.md`, `handover.md`, `infra/keycloak/realm-siber-portal.json`, `infra/keycloak/seed-demo-users.sh`, `infra/keycloak/seed_demo_users.py`, `backend/tests/test_keycloak_demo_seed.py`. API ve migration değişikliği yok. Tam backend paketi entegrasyon branch'inde `84 passed, 0 failed, 0 skipped`; odaklı Keycloak güvenlik testleri `8 passed`. Testler yalnızca marker'ı doğrulanmış geçici PostgreSQL DB'de çalıştırıldı ve DB temizlendi. Gerçek geliştirme realm'inde browser PKCE smoke hâlâ yapılmadı; merge öncesi mevcut `test_student` ve `test_teacher` hesaplarıyla login, access-token `portal-api` audience/rolleri ve FastAPI JWT yetkilendirmesi doğrulanmalı; seed mevcut hesaplara uygulanmamalı.

### Handoff — 2026-11-06 / Developer B — RAG ve frontend devri

#### Doğrulanmış ortak durum

- Bu kayıt `origin/main` `343def3346ec0012b181fe450e1eef99fb1dd9bc` (`343def3`) üzerinden hazırlanmıştır. Son dört first-parent merge: PR #19 `366c25b` (CI), PR #20 `e111e6c` (Keycloak güvenlik), PR #21 `2c7be1f` (Tutor geçmiş/retry/kota), PR #22 `343def3` (Tutor sözleşme dokümantasyonu). PR #11'in `62a2258` concurrency düzeltmesi de `origin/main` atasıdır. PR #20'nin Keycloak hazırlığı, PR #21'in Tutor API geçmişi ve PR #22'nin sözleşme dokümanı main'dedir.
- Ana mimari: Next.js istemcisi → tek FastAPI modüler monoliti → PostgreSQL 16 + pgvector. SQLAlchemy 2 async ve Alembic kullanılır; Keycloak OIDC/PKCE kimliği sağlar. RAG, embedding ve LLM kodu onaylı MVP kapsamında aynı FastAPI uygulaması içinde Python modülleri/provider adapter'ı olarak çalışmalıdır. Yeni mikroservis, Redis, Celery veya ikinci backend onaylı değildir.
- `docs/contracts/tutor.md` ile çalışan backend'in endpoint, JSON, auth/course ownership, idempotency, `200/201/202`, polling, retry ve hata semantiği yetkili kaynaktır. A provider portunu uygulamalı; C yalnız HTTP API kullanmalı. Sözleşme değişikliği A/B/C koordinasyonu ve açık onay gerektirir. OpenAPI, mesaj POST route'u için yalnız `200` gösterirken runtime `200/201/202` döndürüyor; bu dokümantasyon/şema takibidir, client'lar runtime davranışına göre doğrulanmalıdır.
- Test kayıtları: PR #7 güncel-main doğrulamasında izole PostgreSQL ile `84 passed, 0 failed, 0 skipped`, Keycloak odaklı `8 passed`; PR #12 temiz entegrasyon doğrulamasında `88 passed, 0 failed, 0 skipped` raporlandı. Bunlar ilgili önceki doğrulama anlarının sonuçlarıdır; yeni PR'lerin CI sonucu yerine geçmez. Bu devir çalışmasında GitHub CLI (`gh`) bulunmadığından PR review/check durumu teyit edilmedi.

#### Branch ve çalışma durumu

- RAG PR #9 kaynak branch'i `origin/feature/rag-foundation`, HEAD `b91a00c`. İçerdiği temel değişiklikler `60fa7b5` (LLM gateway, PDF ingest, hybrid retrieval/citations), `7fa0423` (model/fallback/streaming) ve `80441a1` (TutorProvider adapter/migration adı) ile merge/style commit'leridir. Branch'in eski merge tabanı `fc6cbcf`; `b91a00c` güncel main'in atası değildir.
- RAG hardening PR #13 kaynak branch'i `origin/fix/rag-hardening`, HEAD `e2a4f78`; PR #9'un `b91a00c` içeriğini taşır ve üstüne `2fa6efe`, `938ef82`, `5043d21`, `af106f2`, `e2a4f78` commit'lerini ekler. `938ef82` eski concurrency testi düzeltmesi güncel main'deki PR #11 `c6b313a` ile örtüşür. Bu branch'ler main'e merge edilmiş sayılmaz ve bütün branch olarak birleştirilmemelidir.
- Yerel `integration/rag-tutor` worktree'si `origin/main` tabanlı yerel taslaktır. İnceleme anında yaklaşık 30 amaçlı path değişikliği vardı; değişiklikler yalnız bu makinedeki worktree'dedir, GitHub'da değildir ve Developer A'nın checkout'unda görünmez. Taslakta provider, içerik/ingest, migration `0005`, config, docs ve testler bulunur. Bağımlılık kurulumu `litellm` wheel indirmesinde takıldığı için bu taslakta pytest ve migration testleri çalıştırılmadı; tam test başarısı iddia edilmemelidir. Bu devir kapsamında bu worktree'ye dokunulmamıştır. A, taslağı doğrudan kullanamaz; remote PR #9/#13 ve sözleşme kaynaklarıyla güncel main üzerinde kendi temiz PR'sini hazırlar.
- PR #10 Web Tutor/frontend kaynak branch ancestry'si eski `origin/feature/web-tutor` (HEAD `387df8a`) ve bunun üstüne UI commit'i ekleyen `origin/feature/frontend-ui` (HEAD `2eaa070`) ile ilişkilidir. İki branch de eski Keycloak/RAG geçmişini içerir ve mevcut main üzerine yığılmış değildir; içlerindeki eski backend, Keycloak ve RAG commit'lerini main'e topluca taşımayın. PR #15 frontend PR'si değildir; eski Tutor API sözleşme değişikliklerini içeriyordu. Bu dokümantasyon çalışması güncel sözleşme olan PR #22 ile main'e alınmıştır (`343def3`). GitHub CLI olmadığından PR'lerin açık/kapalı/review durumu burada doğrulanmamıştır; remote branch'lerin varlığı tek başına PR durumu kanıtı değildir.
- PR #13'teki eski Tutor API dosyaları güncel PR #11/#21 davranışlarını geriletebilir. Özellikle quota ayarları/DB zamanı, history sıra ve sayfalaması, provider beklerken DB transaction/connection ömrü, retry sınırı/idempotency ve güncel Tutor testleri korunmalıdır. RAG'i yalnız mevcut `TutorProvider` portuna bağlayın; HTTP router, auth, enrollment/ownership ve kota mantığını yeniden getirmeyin.

#### Developer A — AI/RAG sorumluluğu

1. `origin/main`'i çekip temiz bir kendi branch'inde, PR #9/#13'ü kaynak materyali olarak kullanarak RAG'i yeniden kurun; eski branch'leri doğrudan merge etmeyin. `integration/rag-tutor` yerel taslağındaki kaydedilmemiş kod size aktarılmış değildir.
2. `backend/app/tutor_api/ports.py` ile `docs/contracts/tutor.md` imza ve hata semantiğini koruyan async `TutorProvider` adapter'ı sağlayın. `course_id` backend tarafından doğrulanmış bağlamdır; retrieval her sorguda kesinlikle bu course_id ile filtrelenmeli, kapsam yoksa kapalı hata vermelidir.
3. Timeout ile sağlayıcı kullanılamaz hatasını ayırın: `TutorProviderTimeout` → `504 tutor_provider_timeout`; unavailable/rate-limit ve diğer tipli hatalar sözleşmedeki ayrı durum/kodlara uymalıdır. Timeout'u genel `LLMError` içinde 503'e dönüştürmeyin. Bilinmeyen upstream sonucu aynı request ID ile otomatik yeniden göndermeyin.
4. Embedding modelini ve 1024 boyutun migration `0005` vector kolonuyla uyumunu sabitleyin. Migration zinciri güncel main'in `0004_tutor_conversations` revision'ından sonra gelmeli; upgrade → downgrade → upgrade yalnız izole PostgreSQL 16 + pgvector test DB'sinde denenmelidir. Var olan geliştirme DB'sinde deneme/temizleme yapmayın.
5. PDF parse/chunk/ingest akışını ve gerçek retrieval citation'larını doğrulayın. `document_id`, `chunk_id`, title/section/page gerçek kayıttan gelmeli; `source_found` citations varlığıyla eşleşmeli. Dokümanların course'suz olmasına izin verilip verilmeyeceğini B ile kararlaştırın; öğrenci retrieval'ında kapsamı gevşetmeyin.
6. Öğrenci girdisi ve doküman metnini güvenilmeyen veri ele alın. Prompt injection testleri ekleyin; anahtarlar yalnız env/secrets içinde olsun. Fake provider testleri hiçbir zaman gerçek LLM'ye gitmemeli.
7. Gerçek LLM ve embedding sağlayıcısı/modelini, öğrenci içeriğinin dış sağlayıcıya aktarım ve saklama koşullarını, maliyet limitini ekip/kurumla netleştirin. Yerel Ollama erişimi önce doğrulanmalıdır; free tier gizlilik politikasını otomatik onay saymayın.
8. Çalıştırma/ingest dokümanı, örnek güvenli env placeholder'ları, test ve sınırlamaları içeren yalnız kendi sahipliğindeki RAG PR'ını güncel `main`'e açın. Tutor HTTP sözleşmesini sessizce değiştirmeyin; gerekirse B ve C ile önce uzlaşın.

#### Developer C — frontend sorumluluğu

1. Güncel `origin/main` tabanında temiz frontend-only branch oluşturun. `origin/feature/web-tutor` ve `origin/feature/frontend-ui` branch'lerini bütün olarak merge etmeyin; eski backend/Keycloak/RAG commit'lerini yeniden taşımayın. Gerekli UI kodunu gözden geçirerek temiz şekilde yeniden kurun.
2. Next.js uygulamasını ve lockfile'ı dahil edin; Keycloak Authorization Code + PKCE kullanın ve API'ye yalnız erişim token'ı gönderin. Issuer/audience `portal-api`, callback, CORS ve token yenileme davranışlarını gerçek ayarlarla doğrulayın.
3. Ders/enrollment ve Tutor ekranlarını yalnız belgelenmiş FastAPI HTTP API'sine bağlayın. `client_request_id` UUID'sini retry sırasında koruyun; `201` ilk başarı, `200` terminal replay, `202` aynı pending iş ve `Retry-After`/polling davranışlarını uygulayın. Hata kodlarını (özellikle 401/403/404/409/422/429/502/503/504) kullanıcıya doğru gösterin.
4. Kaynak kartları gerçek citation metadata'sını gösterir; `source_found=false` iken kaynak uydurmayın. `is_mock=true` ise görünür biçimde demo/mock etiketleyin, canlı API hatasında mock'a düşmeyin.
5. Mesaj geçmişinde `limit`, `before_id` ve `next_before_id` cursor akışını uygulayın; yalnız ilk sayfayı istemek eski konuşma mesajlarını gizler. Polling sonrasında sıra kullanıcı mesajı → aynı turn'deki assistant mesajı olarak korunmalı.
6. Quiz, analytics, feedback, consent UI ve voice/avatar bu ilk gerçek RAG demo kapsamı dışındadır; ayrı onay olmadan eklemeyin. Frontend-only PR açın; lockfile üzerinden install, lint, typecheck, unit tests, build ve browser PKCE/API smoke sonuçlarını ekleyin.

#### Ortak kararlar, test kabulü ve aksiyon

- **A + B:** timeout hata eşlemesi/DB transaction davranışı; migration `0005` zinciri; embedding model ve vector dimension; course'suz doküman politikası; RAG için env ve provider yapılandırması.
- **A + B + C:** mevcut HTTP/provider sözleşmesinin yeterliliği, OpenAPI 201/202 metadata takibi, gerçek citation şekli ve uçtan uca kabul ölçütleri. Sözleşme değişikliği gerekiyorsa önce bu üç kişi yazılı anlaşmalı ve `docs/contracts/tutor.md` sürümlenmeli.
- **Ekip/kurum kararı:** gerçek öğrenci içeriğinin üçüncü taraf LLM/embedding sağlayıcısına aktarımı, saklama/KVKK gereklilikleri, izin verilen model ve maliyet bütçesi. Bu kararlar olmadan hassas/gerçek kurs dokümanlarını dış servise göndermeyin.
- **A'nın backend kabulü:** izole PG16+pgvector üzerinde migration upgrade/downgrade/upgrade; tam backend paketi 0 failed ve 0 unexplained skipped; course isolation, citation, prompt injection, timeout, retry/idempotency ve fake-provider testleri; gerçek sağlayıcıyla gizli veri içermeyen smoke ve doğrulanabilir kaynak çıktısı.
- **C'nin frontend kabulü:** lockfile install, lint, typecheck, test, build; browser PKCE; access token ile profil/ders/enrollment/Tutor akışı; 200/201/202 polling, retry ID, pagination, citations ve hata durumları.
- **Ortak demo kabulü:** Keycloak öğrenci login → kayıtlı ders → Tutor konuşması → gerçek LLM yanıtı → o derse ait gerçek PDF retrieval ve doğrulanabilir citation. Mock testi bu sonucu kanıtlamaz. Test DB'si ayrı olmalı; geliştirme DB'si, realm kullanıcıları ve Docker volume'ları korunmalı.

#### Action Required: Developer A / Developer C

- **Developer A:** güncel `main`'den kendi temiz RAG branch'ini başlatın; PR #9/#13'ten yalnız gerekli uygulama fikirlerini alın; `TutorProvider` portunu ve mevcut HTTP API'yi koruyun; 504 timeout eşlemesi, course isolation, 0005 migration ve sağlayıcı/gizlilik kararlarını B ile kapatın; izole DB ve gerçek sağlayıcı test kanıtlarıyla RAG-only PR açın. `integration/rag-tutor` worktree'si yereldir; bu handover dosyası dışında erişilebilir bir değişiklik paketi değildir.
- **Developer C:** güncel `main`'den frontend-only temiz branch başlatın; eski stacked branch'leri merge etmeyin; Next.js + PKCE + gerçek backend API akışını, 202 polling/retry ve `next_before_id` sayfalamasını tamamlayın; quiz/analytics/voice/avatar'ı kapsam dışında tutun; lint/typecheck/test/build ve browser smoke kanıtlarıyla frontend-only PR açın.
- **Developer B:** HTTP auth, course ownership, Tutor orchestration, quota ve contract davranışının korunduğunu inceleyin; A ile migration/timeout/provider entegrasyonunu ve C ile API/PKCE/CORS uyumunu koordine edin; PR'leri ayrı ayrı gözden geçirin ve ortak demo için izole PostgreSQL test düzenini sağlayın. Hiçbir PR'yi test kanıtı ve review olmadan merge etmeyin.

#### Güvenli çalışma akışı

Her geliştirici işe başlamadan `git fetch origin`, güncel main doğrulaması, `AGENTS.md`, bu handover ve `docs/contracts/tutor.md` okuması yapmalıdır. Kendi izole branch/worktree'sinde yalnız sahip olduğu dosyaları değiştirin; `architecture.pdf`, diğer geliştiricilerin branch/worktree'leri, geliştirme veritabanı ve Keycloak realm'i korunmalıdır. Diff, secrets taraması ve `git diff --check` yapın; ilgili testleri çalıştırıp gerçek sonuçları PR ve kendi tarihli handover kaydına yazın. Yalnız branch'i push edip `base: main` PR açın; force push/merge yok. Review ve merge kararı ekipte kalır.

### Handoff — 2026-11-06 / Developer B — Tutor OpenAPI yanıtları
- Branch: `fix/tutor-openapi-responses`, `origin/main` `6f3ca14` tabanlı; PR açılmadı.
- Tamamlanan: mesaj gönderme endpoint'inin OpenAPI tanımına runtime'daki `200`/`201` `MessageSendResponse`, `202` `MessagePendingResponse` ve `Retry-After` başlıkları eklendi. HTTP runtime davranışı değiştirilmedi.
- Değişen dosyalar: `backend/app/tutor_api/router.py`, `backend/tests/test_tutor_api.py`, `backend/tests/test_tutor_openapi.py`, `docs/contracts/tutor.md`, `handover.md`.
- Sözleşme/güvenlik: `404 resource_not_found`, `retryable` alanının yalnız `MessageRead` içinde olması ve 202/429/503 Retry-After semantiği doğrulandı. API endpoint veya migration değişikliği yok; A'nın RAG modülleri, C'nin frontend'i ve Keycloak yapılandırması değiştirilmedi.
- Testler ve sonuç: OpenAPI regression testleri `2 passed`; tam backend paketi izole PostgreSQL 16 veritabanında `91 passed, 0 failed, 0 skipped`. Yalnız bu test için oluşturulan veritabanına Alembic `0001`–`0004` uygulandı. Test veritabanı temizlendi; geliştirme DB'si ve Docker volume'ları korunup kontrol edildi.
- Bekleyen: PR öncesi son diff/secrets incelemesi. Geliştirme DB'si ve Docker volume'ları korunmalı.

### Handoff — 2026-11-06 / Developer A — RAG sağlayıcısı (temiz PR)
- Branch: `feature/rag-tutor`, `origin/main` `8ac7e8a` tabanlı. PR #9 ve #13 yalnız kaynak olarak kullanıldı, merge edilmedi.
- Tamamlanan: PDF ingest, hibrit arama (pgvector + tam metin), LLM geçidi (Gemini → flash-lite → yerel Ollama), `RagTutorProvider` (`TUTOR_PROVIDER_MODE=rag`), prompt v3, 30 soruluk ölçüm seti ve betikleri.
- #9/#13'e göre yeni: arama kapsamı kapalı (`course_id=None` tüm dersler demek değil); zaman aşımı/kota/erişilemezlik ayrı tipli hatalara gidiyor; DB oturumu LLM çağrısından önce kapanıyor; boş model cevabı "bulamadım" sayılmıyor; boş veya 300 karakterden uzun belge başlığı reddediliyor.
- Eklenen: `backend/app/content/`, `backend/app/llm/`, `backend/app/tutor/`, `backend/evals/`, `backend/scripts/{ask,ingest_pdf,run_eval}.py`, `docs/decisions.md`, RAG testleri. Değişen: `backend/app/core/config.py`, `backend/app/main.py` (yalnız `rag` modunda sağlayıcıyı kurar), `backend/migrations/env.py`, `backend/pyproject.toml`, `.env.example`, `README.md`.
- Değişmeyen: `backend/app/tutor_api/`, `docs/contracts/tutor.md`, Keycloak, `frontend/`. API endpoint değişikliği yok.
- Migration: `0005_content` (`0004_tutor_conversations` sonrası): `documents`, `chunks`. İzole `portal_test_rag` DB'sinde upgrade → downgrade base → upgrade ve `alembic check` temiz.
- Testler: izole PostgreSQL + pgvector üzerinde `144 passed, 0 failed, 0 skipped`. Gerçek sağlayıcı smoke'u (`gemini/gemini-3.5-flash`, `ollama/bge-m3`, NIST SP 800-12r1): HTTP API üzerinden kaynaklı cevap, takip sorusu, konu anlatımı, kaynak dışı soruda `source_found=false`, PDF'i olmayan dersin öğrencisinde `source_found=false`. Bu smoke'ta auth bağımlılığı test içinde değiştirildi; gerçek giriş aşağıdaki ortak demoda denendi.
- Ölçüm: 30 soruluk `evals/nist_tr.jsonl` bu dalın koduyla: doğru parça ilk 6'da 20/20, doğru sayfa 20/20, kaynak dışında "bulamadım" 10/10, başarısız çağrı 0/30, ortanca LLM süresi 3,0 sn, en uzun 21,2 sn. 28 soru LLM'e gitti: 14'ü `flash`, 14'ü `flash-lite` ile cevaplandı (`flash` ücretsiz kotası ölçüm sırasında doldu; bir kez 503, bir kez zaman aşımı yedeğe düştü). 2 soru benzerlik eşiğinde LLM'e gitmeden elendi. Set NIST SP 800-12r1 üzerindedir, Hoca'nın materyaliyle ölçüm değildir.
- Ortak demo smoke (#26 + bu dal, yerel birleşim, izole DB): gerçek Keycloak PKCE girişi → kayıtlı ders → gerçek Gemini cevabı → sayfa numaralı kaynak kartları; yenilemede oturum ve sohbet korunuyor; kaynak dışı soruda "bulamadım" ve "eşleşen bölüm bulunamadı" notu. Öğrenci kaydı SQL ile yapıldı, öğretmen ekranı bu turda denenmedi.
- Bekleyen: öğrenci içeriğinin Gemini'ye gönderilmesi için kurum/KVKK kararı (ücretsiz katman dahil) gerçek öğrenciden önce gereklidir. Öğretmen PDF yükleme ekranı yok; kaynaklar komut satırından yüklenir.
- Diğer geliştiricileri etkileyen: B — `.env.example` içindeki `TUTOR_MAX_CONTENT_CHARS=10000`, kod varsayılanı ve sözleşmedeki 4000 ile uyuşmuyor; bu PR'da değiştirilmedi. C — citation `section` şimdilik her zaman `null`; `title` belge adı, `page` gerçek sayfa. Kullanılan sözleşme alanları değişmedi. Gerçek cevapla tarayıcı smoke'u #26 ile birlikte yapılmalı.

### Handoff — 2026-11-06 / Developer A — Ses backend'i (genel sesle)
- Branch: `feature/voice-backend`, `feature/rag-tutor` (#28) üzerine. #16 yalnız kaynak; `frontend/` değişmedi.
- Eklenen uçlar: `GET /api/v1/voice/config`, `POST /api/v1/voice/transcribe` (ham `audio/*` gövde), `GET /api/v1/voice/messages/{id}/speech`. Varsayılan `VOICE_*_PROVIDER=none`, yani özellik kapalı gelir ve uçlar 503 döner. Tutor sözleşmesi ve mevcut JSON alanları değişmedi.
- Değişen B dosyası: `backend/app/tutor_api/service.py` içine yalnız okuma yapan `get_completed_answer` eklendi (sahiplik ve ders kontrolü `get_conversation` üzerinden).
- Ses Hoca'nın sesi değildir (Piper `tr_TR-dfki-medium`); Hoca'nın yazılı izni olmadan klonlama yok. Modeller yerelde çalışır, öğrenci sesi dışarı gitmez.
- Migration yok. Yeni isteğe bağlı bağımlılıklar: `.[voice]` (`faster-whisper`, `piper-tts`, `av<19`).
- Ses uçlarında öğrenci başına kota: `VOICE_REQUESTS_PER_MINUTE=20`, aşılınca 429 ve `Retry-After`. Sayaç bellekte (tek süreç).
- İngilizce terimler yalnız genel ses için Türkçe okunuşla yazılır (`respell_for_turkish_voice`); ekrandaki ve saklanan metin değişmez, klon ses bunu kullanmaz. Whisper terimleri doğru duydu; kulakla değerlendirme bekliyor.
- Bekleyen: arayüz (`feature/voice-ui`), gerçek mikrofonla tarayıcı denemesi.
- Diğer geliştiricileri etkileyen: C — citation `section` şimdilik her zaman `null`; `title` belge adı, `page` gerçek sayfa. Kullanılan sözleşme alanları değişmedi.
### Handoff — 2026-11-06 / Developer B — Tutor mesaj sınırı tutarlılığı
- Branch: `codex/tutor-max-content-limit-4000`, `origin/main` (`8ac7e8a`) tabanlı; commit/push yapılmadı.
- Tamamlanan: `.env.example` içindeki `TUTOR_MAX_CONTENT_CHARS` örneği 10.000'den 4.000'e hizalandı. Kod varsayılanı ve `docs/contracts/tutor.md` değişmedi; endpoint, provider, migration veya çalışma zamanı kodu değişikliği yok.
- Doğrulama: örnek env ile Settings değeri 4.000 yüklendi; 4.001 karakterlik içerik mevcut servis tarafından DB/provider çağrısından önce `content_too_long` olarak reddedildi. `git diff --check` ve secret taraması tamamlandı. DB migration veya tam backend paketi çalıştırılmadı; config örneği düzeltmesi bunları gerektirmiyor.
- PR #28 entegrasyon notu: RAG modülleri mevcut TutorProvider portu ve course scope ile uyumlu; migration `0005_content` `0004_tutor_conversations` sonrasına bağlı. Genel `LLMError`'ın `TutorProviderUnavailable` olarak eşlenmesi, sonucu belirsiz olabilecek bağlantı hatalarını retryable yapabilir; A ile hata sınıflandırması/idempotency güvenliği gözden geçirilmeli.
- Bekleyen: PR #17 `requirements.lock`, PR #28'in `litellm`, `pgvector`, `pymupdf` bağımlılıklarını içermiyor; kilidin sahibi Developer A ile son bağımlılık setine göre güncellenmesi koordine edilmeli.

### Handoff — 2026-11-06 / Developer C — frontend-only temiz branch
- Branch ve PR: `feature/frontend`, `origin/main` `6f3ca14` tabanlı; PR `feature/frontend -> main`. Yalnız `frontend/` ve bu handover kaydı değişti. Eski `feature/web-tutor` ve `feature/frontend-ui` dalları merge edilmedi; UI kodu `frontend/` olarak gözden geçirilip taşındı, içlerindeki backend/Keycloak/RAG commit'leri alınmadı. `feature/frontend-ui -> feature/web-tutor` için açılmış bir PR varsa kapatılmalı.
- Son merge commit (varsa): yok.
- Tamamlanan iş: Next.js 16 uygulaması ve lockfile; Keycloak Authorization Code + PKCE (`portal-web`), token `sessionStorage`'da; rol yönlendirmesi (öğretmen/admin `/hoca`, diğerleri `/dersler`); öğrenci ders listesi ve AI Tutor; öğretmen ders oluşturma ve kayıt ekleme/çıkarma. Güncel sözleşmeye uyum: `201/200/202` ayrımı ve `Retry-After` ile polling, retry'da `client_request_id` koruma kuralı (`retryable`, ağ hatası, 503), `limit`/`before_id`/`next_before_id` ile mesaj geçmişi sayfalama, `409`/`422`/`429`/`502`/`503`/`504` mesajları, `source_found=false` iken sağlayıcı metni + "eşleşen bölüm bulunamadı" notu, `is_mock` etiketi her cevapta.
- Smoke sırasında bulunup düzeltilen hatalar: (1) sayfa yenilenince ders isteği token'sız gidip `401` alıyor ve oturumu kapatıyordu; token ref'i artık kullanıcıyla aynı anda ayarlanıyor. (2) Kaynak bulunamadığında sağlayıcının metni sabit metinle değiştiriliyor ve mock etiketi gizleniyordu; artık metin olduğu gibi gösteriliyor.
- Değişen modüller: `frontend/` (app, components, lib, testler, `next.config.ts`, README). Backend, migration, Keycloak realm, `docs/` değişmedi.
- API/provider sözleşmesi değişti mi?: Hayır.
- Migration ve .env.example değişikliği?: Yok. Yeni npm bağımlılıkları: `@fontsource-variable/newsreader`, `@fontsource-variable/hanken-grotesk` (CSP `font-src 'self'`), `vitest` (dev).
- Çalıştırılan testler ve sonuçları: `npm ci`; `npm run lint` temiz; `npx next typegen` + `npx tsc --noEmit` hatasız; `npm test` 30/30; `npm run build` başarılı. CI'daki frontend adımlarının aynısı.
- Manuel smoke (2026-11-06, yerel): Temiz Docker volume'larıyla PostgreSQL 16 + Keycloak 26.3.3, `alembic upgrade head` (`0004`), `seed_demo_users.py` ile `test_student`/`test_teacher`, Admin REST ile yalnız `view-users` rollü `portal-enrollment-reader`, backend `TUTOR_PROVIDER_MODE=mock`. Headless Chrome ile gerçek PKCE girişi: 23/23 kontrol geçti (S256 + `portal-web`, öğrenci ilk girişte portal ID'si, öğretmen ders oluşturma `201`, kayıt `201`, tekrar kayıt `409` mesajı, öğrenci Tutor iki mesaj `201`, mock etiketi, yenilemede oturum ve geçmiş). Ek: 30 tur/60 mesajlık sohbette sayfalama ve sıra doğru; dakika kotası dolunca `429` mesajı; `TUTOR_PROVIDER_MODE=unconfigured` ile `503` "AI sağlayıcısı henüz bağlı değil" + "Tekrar dene", sahte cevap yok. Gerçek RAG sağlayıcısı olmadığı için gerçek cevap/citation görüntüsü test edilmedi.
- Mock kalan işlevler: Yok. Quiz, gelişim, sınıf özeti ve avatar yer tutuculu "Hocayla ders" ekranları bu PR'dan çıkarıldı; etiketli örnek veriyle ayrı bir PR'da (`feature/frontend-demo-screens`, base `feature/frontend`) ekip onayına sunulacak.
- Bilinen risk/hata: Kayıt ekleme yalnız portal UUID'siyle (öğrenci arama ucu yok). Kalan soru hakkı ucu olmadığı için Tutor'da varsayılan sınırlar (dakikada 10, günde 200) metin olarak yazıyor; backend ayarı değişirse metin uymaz. Ders/kayıt hataları `code` taşımadığı için mesajlar HTTP durumundan seçiliyor.
- Sıradaki kişinin tam görevi: B: PR incelemesi; ders/enrollment hatalarına da Tutor'daki gibi `code` eklemek isteyip istemediğine karar. A: RAG sağlayıcısı gelince ortak demo smoke'u (gerçek cevap + citation kartları). C: demo ekranları PR'ı ve ortak smoke.
- İhtiyaç duyulan onay veya dosya: PR review (B); demo ekranlarının ilk demoya girip girmeyeceği için ekip kararı.

#### Action Required (Developer C'den): Developer A / Developer B
Bu blok, A ve B'nin Codex/Claude agent'ları için yazıldı. Bu kayıt PR #26 merge edilene kadar yalnız `origin/feature/frontend` dalındaki `handover.md`'de bulunur; okumak için `git fetch origin && git show origin/feature/frontend:handover.md`. Kendi sahipliğin dışındaki dosyaları değiştirme; sözleşme veya migration değişikliği gerekiyorsa önce A-B-C onayı al (§9.3).

**Frontend'in dayandığı sözleşme (değiştirmeden önce C'ye haber verin):**
- Kod: `frontend/lib/api.ts` (HTTP istemcisi, hata kodu → Türkçe mesaj), `frontend/lib/tutor.ts` (Tutor istemcisi, polling, sayfalama, retry kuralı), `frontend/components/tutor-chat.tsx` (cevap ve kaynak gösterimi), `frontend/lib/courses.ts` (ders/kayıt).
- Tutor hata gövdesinde `code` alanı okunur (`docs/contracts/tutor.md` §5). Yeni bir Tutor hata kodu eklenirse `frontend/lib/api.ts` içindeki `MESSAGES` tablosuna da girmelidir; C'ye bildirin.
- Cevaptaki `[n]` işareti `citations[n-1]`'e bağlanır; kaynak etiketi `title`, `section`, `page`'den kurulur. `source_found=false` iken frontend sağlayıcının `content` metnini olduğu gibi gösterir ve kaynak listesi göstermez. `is_mock=true` cevaplarda görünür etiket vardır.

**Developer A (Selim) — yapılacaklar:**
1. RAG sağlayıcısını `origin/main` tabanlı yeni, yalnız RAG içeren bir branch'te kur (§"Developer A — AI/RAG sorumluluğu"). #9 (`feature/rag-foundation`) ve #13 (`fix/rag-hardening`) yalnız kaynak materyaldir; bütün olarak merge etme.
2. Citation çıktısı frontend'in gösterebileceği biçimde olmalı: `document_id` ve `chunk_id` gerçek UUID; `title` 1–300 karakter ve öğrencinin tanıyacağı belge adı (dosya yolu değil); `section` ve `page` biliniyorsa doldurulmalı; cevap metnindeki `[1]`, `[2]` numaraları `citations` sırasıyla birebir eşleşmeli; `[n]` en fazla iki basamaklı olmalı.
3. Kaynak bulunamazsa `source_found=false`, `citations=()` ve öğrenciye yönelik açıklayıcı bir `answer` döndür; frontend bu metni değiştirmeden gösterir. Sabit bir metin beklenmiyor.
4. PR #10 (`feature/web-tutor -> feature/rag-foundation`): frontend'i PR #26 (`feature/frontend -> main`) yeniden kurdu; içindeki `frontend/` kodu #26'ya taşındı. #26 merge edilince #10'u kapat. `scripts/demo.sh`, `docs/demo.md`, `backend/scripts/seed_demo_course.py` gibi frontend dışı parçalar gerekiyorsa RAG PR'ında ya da ayrı bir PR'da `main` üzerine yeniden öner.
5. PR #16 (`feature/voice-twin`) ve PR #18 (`feature/answer-feedback`) eski stacked branch'lere dayanıyor ve `frontend/app`, `frontend/lib` altındaki eski yapıyı değiştiriyor; #26'dan sonra bu frontend değişiklikleri doğrudan uygulanamaz. Bunlarda `frontend/` dosyalarını değiştirme. Backend kısımlarını RAG merge edildikten sonra `main` üzerinde ayrı PR'lar olarak aç; UI tarafını C, #26'nın yapısına ekleyecek.
   - #18 yeni migration ve HTTP sözleşmesi ekliyor: önce `docs/contracts/tutor.md` değişikliğini A-B-C onayına sun; migration numarası `main`'deki zincire (ve RAG'in `0005`'ine) göre belirlenmeli.
   - #16 ses/avatar: handover'a göre "Öncelik 2"; gerçek hoca sesi/görüntüsü yazılı izin olmadan kullanılamaz, AI etiketi zorunlu.
6. RAG PR'ı hazır olunca ortak demo smoke: öğrenci girişi → kayıtlı ders → Tutor sorusu → gerçek cevap + o derse ait gerçek citation. C bunu tarayıcıda doğrular.

**Developer B (Atahan) — yapılacaklar:**
1. PR #26'yı incele (frontend-only; `main` ile senkron, CI yeşil). PR #27 demo ekranları için ekip kararı ver: ilk demoya girecek mi, yoksa kapatılsın mı.
2. Karar ver ve C'ye bildir: ders/enrollment hatalarına (`backend/app/courses/router.py`) Tutor'daki gibi problem+json `code` eklenecek mi? Şu an yalnız `{"detail": ...}` dönüyor; frontend mesajı HTTP durumundan seçiyor (`frontend/lib/courses.ts` → `enrollErrorText`, `createCourseErrorText`). Eklenirse kod adlarını C'ye ilet.
3. Frontend'de karşılığı bekleyen backend uçları (öncelik sırasıyla, her biri ayrı PR ve sözleşme onayı ile): öğrenci arama (kayıt için; yalnız id + display_name, öğretmen/admin, sayfalı), KVKK/araştırma rızası (`/me` alanı + kaydetme ucu), kalan Tutor kotası, cevap geri bildirimi (A'nın #18'i ile koordine), citation `excerpt` (A ile). İlk RAG demosu için hiçbiri blocker değil.
4. A'nın RAG PR'ı ile #16/#18 yeniden kurulurken HTTP sözleşmesi ve migration zincirinin korunmasını gözet.
- 2026-11-06 / Developer C — PR #26 review düzeltmeleri (B'nin istekleri): (1) "Tekrar dene" yalnız aynı `client_request_id` yeniden gönderilebildiğinde görünür (ağ hatası, polling süresi dolması, `429`, `503`, `retryable: true`); `retryable: false` terminal başarısızlıklarda (`502`/`504`/`409`) düğme yok, yeni ID ile otomatik yeniden gönderim kaldırıldı. Polling süresi dolunca artık sahte `504` değil, yeniden gönderilebilir `pending_timeout` döner. (2) Giriş ekranındaki örnek cevap kartı "Örnek görünüm: gerçek bir AI cevabı ya da kaynak değil" olarak etiketlendi. (3) `npm audit`: iki kritik uyarı (vitest 3 ve tinypool, yalnız dev) `vitest` `^4.1.12`'ye geçilerek kapandı (`@types/node` 20 ile uyumlu). Kalan 8 orta seviye uyarı `eslint-config-next 16.4.5` → `typescript-eslint 8.72.1` → `minimatch 10.2.x` zincirinden; upstream'in son sürümü de `minimatch ^10.2.2` istediği için zorlanmadı. Yalnız lint aracında, girdiler projenin kendi glob ayarları; `npm audit --omit=dev` 0. Kontroller: `npm ci`, lint, `next typegen` + `tsc`, `npm test` 34/34, `npm run build` başarılı.

### Handoff — 2026-11-06 / Developer A — Ses arayüzü (Developer C alanında)
- Branch: `feature/voice-ui`, `feature/frontend` (#26) üzerine. Yalnız `frontend/` ve bu kayıt. Çalışması için `feature/voice-backend` gerekir; o yokken veya `VOICE_*_PROVIDER=none` iken ses düğmeleri görünmez, mevcut akış değişmez.
- Eklenen: `frontend/lib/voice.ts`, `frontend/lib/voice.test.ts`, `frontend/components/voice-controls.tsx`. Değişen: `frontend/components/tutor-chat.tsx` (mikrofon, Dinle, Sesli sohbet), `frontend/next.config.ts` (`media-src 'self' blob:`, `microphone=(self)`).
- Yazı ve ses aynı sohbettedir: her cevap kaynaklarıyla yazılı görünür, ses yalnız ek olarak okunur. Ses etiketi her cevabın yanında gösterilir.
- Geri bildirim (👍/👎) bu dalda yok; sözleşme onayı bekliyor.
- 2026-11-06 / Developer C — PR #26 son retry düzeltmesi (B'nin ikinci incelemesi): (1) `429` ve `503` `Retry-After` gönderirse "Tekrar dene" süre dolana kadar pasif, kalan süre "59 sn / 3 dk / 2 sa" olarak gösteriliyor; sohbet açarken gelen `429` uyarısına da süre ekleniyor. (2) Aynı `client_request_id` artık yalnız şu hata kodlarında yeniden kullanılıyor: `network_error`, `pending_timeout`, `tutor_rate_limited`, `tutor_provider_unavailable`, `tutor_provider_rate_limited` (+ `retryable: true` cevap). Beklenmeyen istemci hataları ve bilinmeyen kodlar terminal; daha önce durum kodu 0 sayılıp yeniden denenebiliyordu. (3) `retryable: false`, `202` polling ve `200` terminal replay davranışı korunuyor ve testlendi. Ayrıca "Sorun sohbet geçmişinde duruyor" notu kayıt oluşmayan durumlarda (`429`, ağ hatası, polling süresi) gösterilmiyor. Kontroller: `npm ci`, lint, `next typegen` + `tsc`, `npm test` 52/52, `npm run build`, `npm audit --omit=dev` 0. Tarayıcı smoke: ana akış 23/23; dakikada 1 kota ile `429` → düğme pasif ve geri sayım (59 sn) → süre dolunca aktif → aynı istek kimliğiyle yeniden gönderim `201`.

### Handoff — 2026-11-06 / Developer A — `tutor_api` test boşlukları
- Branch: `test/tutor-api-edges`, güncel `main` tabanlı. Yalnız test: `backend/tests/test_tutor_api_edges.py`. Uygulama kodu, API, sözleşme ve migration değişmedi; hata bulunmadı.
- Kapsanan: geçersiz sağlayıcı sonucu (502), beklenmeyen istisnada bilgi sızmaması, süresi dolan üretim (`generation_outcome_unknown`, yeni üretim yok), 4000 karakter sınırı, boş mesaj, başlık sınırı, başka sohbetin `client_request_id`'si (409), yabancı ve olmayan kaynakta aynı 404, kaydı silinen öğrenci, sayfalama sınırları, yabancı imleç, saklanan atıflar.
- Gözlem (B için, karar gerekmiyor): erişilemeyen `course_id` ile liste 404 değil, 200 ve boş liste dönüyor. Hiçbir şey sızmıyor; test bu davranışı sabitledi.
### Handoff — 2026-11-06 / Developer A — #28 inceleme düzeltmesi: belirsiz upstream sonucu
- Sorun: bağlantı kopması gibi sonucu belirsiz hatalar yeniden denenebilir sayılıyor ve yedek modele geçiliyordu; ayrıca `openai/` modellerinde SDK isteği sessizce 3 kez gönderiyordu (gerçek soketle ölçüldü).
- Değişen: `backend/app/llm/gateway.py`, `backend/app/tutor/provider.py`, `backend/app/core/config.py` (`llm_timeout_seconds` 20 → 40), `.env.example`, `docs/decisions.md` (K17), testler. `tutor_api`, sözleşme, migration ve frontend değişmedi.
- Davranış: zaman aşımı 504, bağlantı kopması ve 500/502/504 502 `tutor_provider_error`; ikisi de `retryable=false`, aynı ID 200 ile aynı başarısızlığı döndürür, ikinci üretim olmaz. Bağlantı hiç açılmadıysa, sağlayıcı reddettiyse (4xx, 503) veya kota dolduysa yedeğe geçilir ve yeniden deneme güvenli kalır.
- C için: frontend değişikliği gerekmiyor; #26 `tutor_provider_error` ve `tutor_provider_timeout` kodlarını zaten terminal sayıyor.
- Etki: birincil model yanıt vermezse artık yedek modele geçilmez, öğrenci hata görür ve soruyu kendisi yeniden gönderir.
- Test yalıtımı: LiteLLM import edilirken `.env`'i süreç ortamına yüklediği için `Settings(_env_file=None)` kullanan bir test yerelde gerçek Ollama'yı çağırabiliyordu; `tests/conftest.py` artık `LITELLM_MODE=PRODUCTION` ayarlıyor.
- Testler: izole PostgreSQL + pgvector üzerinde `185 passed, 0 failed, 0 skipped` (iki kez). Migration upgrade → downgrade base → upgrade ve `alembic check` temiz. Gerçek sağlayıcı smoke'u geçti. 30 soruluk ölçüm bu düzeltmeden sonra yeniden koşulmadı.

### Handoff — 2026-11-06 / Developer B — PR #28 belirsiz 503 terminal davranışı
- PR #28 `feature/rag-tutor` üzerinde `litellm.ServiceUnavailableError` artık güvenli ret sayılmıyor; `LLMOutcomeUnknown` olarak terminal kalıyor. Yedek modele geçiş ve aynı `client_request_id` ile yeniden üretim engelleniyor.
- Tutor API sonucu mevcut sözleşmeyi koruyor: `502 tutor_provider_error`, kayıtlı `retryable=false`; aynı ID tekrarında `200` terminal replay. Endpoint/schema/migration veya frontend değişikliği yok; #26 bu kodu zaten terminal ele alıyor.
- Testler: yerel sahte Gemini HTTP 503’ünde upstream istek sayısı 1; API’de aynı-ID terminal replay; bağlantı kopması/timeout tek çağrı; güvenli ConnectError/429 fallback testleri korundu. İzole tmpfs PostgreSQL üzerinde migration upgrade → downgrade base → upgrade + `alembic check`; tam backend paketi `187 passed, 0 failed, 0 skipped`.
- CI bu commit push edildiğinde yeniden tetiklenecek; gerçek Gemini anahtarı kullanılmadı. Frontend lint/typecheck/test/build bu değişiklikte değişmedi ve push sonrası GitHub CI ile doğrulanacak.

### Handoff — 2026-11-06 / Developer B — PR #30 current-main sync and validation
- PR #30 `test/tutor-api-edges` güncel `origin/main` (`23feae3`, PR #28 dahil) üzerine normal merge ile senkronize edildi. Tek çakışma `handover.md` sonundaki eşzamanlı kayıt eklemeleriydi; PR #30'un Developer A kaydı ile main'deki Developer A/B #28 kayıtları birlikte korundu.
- Üretim kodu, HTTP sözleşmesi ve migration değiştirilmedi. PR farkı yalnız `backend/tests/test_tutor_api_edges.py` ve bu handover kaydıdır.
- Doğrulama: PR #30 odak testleri 21/21; tam backend paketi 208 geçti, 0 başarısız, 0 atlandı. İzole geçici PostgreSQL/pgvector veritabanında migration upgrade → downgrade base → upgrade ve `alembic check` temiz. `git diff --check` temiz. Frontend bu PR'da değişmedi; frontend CI mevcut PR akışında yeşildi ve senkronizasyon sonrası yeniden tetiklenecek.
- Bekleyen: senkronize branch'i normal push etmek ve yeni head için GitHub CI sonuçlarını doğrulamak; PR merge edilmedi.

### Handoff — 2026-11-06 / Developer A — Bağımlılık kilidi
- Branch: `chore/dependency-lock` (#17), güncel `main` ile birleştirildi; `backend/requirements.lock` RAG bağımlılıklarıyla yeniden üretildi (87 paket, hash'li). `pgvector/pgvector:0.8.7-pg16` ve `postgres:16.15-alpine` etiketleri sabitlendi.
- Doğrulama: boş venv'e `--require-hashes` ile kurulum, izole DB'de `alembic upgrade head`, `208 passed, 0 failed, 0 skipped`.
- Kilit `.[voice]` paketlerini içermez; ses isteğe bağlı kaldığı için ayrıca kurulur.
- B için: CI hâlâ `pip install -e ".[dev]"` ile kuruyor; kilitten kurmak ayrı bir değişiklik.

### Handoff — 2026-11-06 / Developer B — PR #17 lockfile CI ve ses kurulumu
- Branch: `chore/dependency-lock`, PR #17; başlangıç head `35d5c5a` (`origin/main` `4d6f730` üzerine kuruluydu). PR kaynağı korunarak CI/kurulum doğrulaması eklendi.
- Tamamlanan: GitHub Actions artık `requirements.lock` dosyasını `pip --require-hashes` ile kurar, ardından projeyi `--no-deps` ile editable kurup `pip check` çalıştırır. Böylece eksik/yanlış hash kurulumda başarısız olur ve kilit dışı eksik metadata bağımlılıkları kontrol edilir. CI ayrıca Compose dosyasını başlatmadan doğrular ve migration sonrası `alembic check` yapar; pgvector hizmet etiketi PR'daki sabit `0.8.7-pg16` ile eşleşir.
- Değişen dosyalar: `.github/workflows/ci.yml`, `.gitignore`, `README.md`, `handover.md`. Üretim kodu, API, migration ve PR #31 kaynak kodu değişmedi.
- Ses stratejisi: standart `requirements.lock` hafif/normal backend kapsamı olarak kalır. PR #31'in `[voice]` extra'sı main'e alındıktan sonra ses ortamı için `[dev,voice]` tam hash kilidi `requirements-voice.lock` üretir ve onunla kurulur. Piper modelleri `backend/models/piper/` altında yerel tutulur ve Git ignore edilir; `av` wheel'i hedef OS/Python ile doğrulanmalı, kaynak derlemesi gerekiyorsa FFmpeg geliştirme kütüphaneleri hedef imajda sabitlenmelidir. Bu devir PR #31 bağımlılıklarını veya model dosyalarını taşımıyor.
- Doğrulama: temiz Python 3.12 venv'inde Windows x64 üzerinde `pip install --require-hashes -r backend/requirements.lock`, `pip install --no-deps -e backend` ve `pip check` başarılı. Geçersiz hash negatif kontrolü `pip` tarafından reddedildi. Ayrı PostgreSQL/pgvector `0.8.7-pg16` konteynerinde (yalnız tmpfs, Docker volume yok) migration upgrade → downgrade base → upgrade ve `alembic check` temiz; tam backend paketi `208 passed, 0 failed, 0 skipped`. Docker Compose config ve workflow YAML parse başarılı; `pgvector/pgvector:0.8.7-pg16` ve `postgres:16.15-alpine` imajları çekilerek tag'leri doğrulandı. `git diff --check` ve secrets taraması push öncesi tamamlanacak.
- Ses kurulumu: `faster-whisper`, `piper-tts`, `av` normal lockfile'a eklenmedi; #31'in `[voice]` extra'sı merge edildikten sonra ayrı `requirements-voice.lock` üretilmesi ve OS/Docker hedeflerinin ayrıca test edilmesi README'de anlatıldı. Model ikilileri `backend/models/piper/` ignore edilir.
- Bekleyen: son secret/diff incelemesi, yalnız PR #17 branch'ine normal push ve güncel commit için GitHub Actions doğrulaması. Merge yapılmadı.

### Handoff — 2026-11-06 / Developer B — Demo izolasyon preflight hazırlığı
- Branch: `codex/demo-isolation-preflight`, `origin/main` (`df70b59`, PR #17 dahil) tabanlı. PR #32 (`feature/demo-setup`, head `da0e85f`) değiştirilmedi.
- Amaç: demo kurulumunun mevcut geliştirme PostgreSQL/Keycloak kaynaklarını seçmesini engelleyecek B-sahipli, fail-closed preflight arayüzü hazırlamak. A'nın `scripts/demo.sh`, demo seeder'ı veya Keycloak seeder'ı düzenlenmedi.
- Değişen/eklenen dosyalar: `infra/docker-compose.demo.yml`, `demo.env.example`, `backend/scripts/demo_preflight.py`, `backend/tests/test_demo_preflight.py`, `docs/demo-isolation.md`, `handover.md`.
- Arayüz: ayrı `.env.demo`; rastgele son ekli `siber-demo-<owner>-<8-hex>` Compose projesi; PostgreSQL `portal_demo*` DB ve ayrı `keycloak_demo*` DB; loopback portları; Compose config'te sabit `container_name`, external volume, paylaşılan volume veya dev portu ret. `verify`, container/project/volume etiketlerini, canlı PostgreSQL cluster kimliğini ve OIDC issuer'ını eşleştirir. `migrate` yalnız doğrulamadan sonra `alembic upgrade head` çalıştırır; `stamp` ve cleanup komutu yoktur. Migration alt sürecine Keycloak, demo-user veya LLM sırları aktarılmaz.
- API/provider/migration şeması değişmedi; yeni servis veya bağımlılık eklenmedi. `scripts/demo.sh` entegrasyonu Developer A'nın onay/uygulamasını bekliyor; kesin çağrı sırası `docs/demo-isolation.md` içinde.
- Testler: preflight + Keycloak seed odaklı paket `22 passed`; tam backend paketi izole tmpfs PostgreSQL üzerinde `222 passed, 0 failed, 0 skipped`. Test DB'sinde Alembic upgrade → downgrade base → upgrade ve `alembic check` başarılı. Sentetik `.env.demo` ile Compose `plan` başarılı. Demo Compose `up`, canlı demo Keycloak, demo seed veya browser akışı çalıştırılmadı; mevcut geliştirme container/volume'larına dokunulmadı. Geçici `.env.demo` ve yalnız test için oluşturulan volume'suz PostgreSQL container temizlendi. Ruff bu ortamda kurulu değildi; lint çalıştırılmadı.
- Bekleyen/koordinasyon: A, kendi `scripts/demo.sh` akışını plan → isolated compose up → verify → guarded migrate → verified issuer seed → ayrı API/web env profilleri sırasına bağlamalı. A ayrıca kurs sahibi kontrolü, sadece açıkça seçilen demo belgelerini iliştirme ve `kcadm` gizli yapılandırmasını kesintide silme düzeltmelerini tamamlamalı. Bu dal A'nın değişiklikleriyle birleştirilmeden önce ortak review gerekli.
- Durum: bağımsız preflight taslağı test edildi; gerçek başlatma ve migration izolasyonu canlı kaynaklarda doğrulanmadığı için #32 entegrasyon/merge için hazır değil.

### Handoff — 2026-11-06 / Developer B — Backend entegrasyon regresyon testleri
- Branch/worktree: `test/backend-integration-regression`, güncel `origin/main` (`f68bbbe`) tabanlı ayrı worktree.
- Eklendi: `backend/tests/test_tutor_api.py` içinde imzalı JWT → yerel kullanıcı profili/Keycloak `sub` → öğrenci/ders yetkisi → pgvector kurs kapsamlı retrieval → gerçek chunk metadata'sı taşıyan API citation'ı → aynı `client_request_id` için `201`/`200` terminal replay akışını birleştiren dikey entegrasyon testi. Deterministik embedding ve sahte LLM kullanır; gerçek Gemini/Ollama işlevini kanıtlamaz.
- Ek assertions: öğretmen rolünün öğrenci Tutor uçlarına erişememesi, başka kullanıcının konuşmayı görememesi, kayıtlı olmayan kursa erişememesi, diğer kurs chunk'ının prompt'a girmemesi ve replay'de ikinci LLM çağrısı olmaması.
- Üretim kodu, API sözleşmesi, frontend, Keycloak yapılandırması ve migration değişmedi. `architecture.pdf` ve mevcut worktree'ler korunmuştur.
- Doğrulama: yalnız test için oluşturulmuş, volume'suz/tmpfs pgvector container'ında migration `upgrade head → downgrade base → upgrade head` ve `alembic check` başarılı; hedef DB, container kimliği ve container IP/port migration öncesi doğrulandı. Tam backend: `223 passed, 0 failed, 0 skipped`; test paketi gerçek dış servis kullanmadı. 14 Pydantic/LiteLLM `ReadOnly` TypedDict uyarısı görüldü.
- Kapsam sınırı: gerçek Keycloak, gerçek Gemini/Ollama ve canlı RAG davranışı test edilmedi. Değişiklik commit/push/merge edilmedi.

### Handoff — 2026-11-06 / Developer A — Sınıf demosu kurulumu
- Branch: `feature/demo-setup`, güncel `main` tabanlı. Eklenen: `scripts/demo.sh`, `backend/scripts/seed_demo_course.py`, `docs/demo.md`, `backend/tests/test_seed_demo_course.py`. API, sözleşme ve migration değişmedi.
- Profil, ders ve kayıt servisler üzerinden yazılır; demo hesapları `test_student` ve `test_teacher`.
- Hesap kimliği Keycloak'tan okunur; admin parolası argv'ye geçmez, konteynerin kendi ortamından alınır.

### Handoff — 2026-11-08 / Developer A — #32 demo, #35 yalıtım arayüzüne bağlandı
- `scripts/demo.sh` artık B'nin sırasını izliyor: `demo_preflight.py plan` → yalıtılmış `docker compose --project-name ... -f docker-compose.yml -f docker-compose.demo.yml up` → `verify` → `migrate` → demo hesapları (doğrulanmış issuer) → demo dersi → isteğe bağlı kaynak PDF → API ve web.
- B'nin istediği üç düzeltme: (1) seed, aynı kod/dönemdeki başka öğretmenin dersini reddediyor; (2) kaynak yalnız açıkça verilince bağlanıyor (`DEMO_SOURCE_PDF` ya da `--attach-document`), `--attach-unassigned` kaldırıldı; (3) `kcadm` geçici yapılandırması kesintide de siliniyor (`trap`).
- Yeni: `backend/scripts/demo_env.py` her sürece yalnız gerekeni verir (web'e sır yok). `backend/app/core/config.py`: `PORTAL_ENV_FILE` ayarlıysa `.env` yerine o dosya okunur; ayarlı değilse davranış aynı. B için: paylaşılan dosyada küçük, geriye uyumlu değişiklik.
- `demo_preflight.py`, `demo.env.example` ve `docker-compose.demo.yml` değiştirilmedi.
- **İlk canlı deneme (2026-11-08)** yalıtılmış demoyu baştan sona çalıştırdı: preflight → `verify` → `migrate` → hesaplar → ders → kaynak PDF → API ve web. Tarayıcıda `test_student` ile demo Keycloak'ına (`127.0.0.1:8181`) giriş, gerçek Gemini cevabı ve sayfa numaralı kaynaklar.
- Canlı denemede bulunan ve düzeltilen B dosyası hataları (`backend/scripts/demo_preflight.py`, B için işaretli):
  1. Docker adlandırılmış volume'u `HostConfig.Binds` içinde de gösteriyor; "Binds boş olmalı" kontrolü doğru kurulmuş DB'yi reddediyordu. Artık yalnız demo volume'u dışındaki girdiler reddediliyor.
  2. Volume etiketleri konteynerin `Mounts` bilgisinde yok; `docker volume inspect` ile okunuyor. Kontrolün kendisi değişmedi.
  İkisine gerçek Docker çıktısı biçiminde test eklendi.
- Canlı denemede bulunan A hataları: (1) çalışan kendi konteynerlerimiz portu tuttuğu için ikinci çalıştırma reddediliyordu; proje konteynerleri çalışıyorsa port kontrolü atlanıyor, `verify` yine çalışıyor. (2) Editable kurulum `app`'i başka bir checkout'a bağlayabiliyor; `demo_env.py` artık `PYTHONPATH`'i bu checkout'a sabitliyor. Bu yüzden ilk denemede ingest geliştirme DB'sine bağlanmış, yabancı anahtar hatasıyla reddedilmişti; geliştirme DB'sine hiçbir şey yazılmadı.

### Handoff — 2026-11-08 / Developer C — #33 ses arayüzü inceleme düzeltmeleri (B'nin incelemesi)
- Branch: `feature/voice-ui` (#33). Yalnız `frontend/` ve bu kayıt; backend ve ses API sözleşmesi değişmedi. #33 merge edilmeyecek; #31 main'e girince güncel main ile senkronize edilip son CI/entegrasyon testi yapılacak.
- (1) İptal ve sayfadan çıkış: kayıt sırasında "İptal" düğmesi var. İptalde ve sohbet sayfasından çıkışta kayıt `cancelled` işaretlenir, `MediaRecorder.onstop` yükleme yapmaz, devam eden `/transcribe` isteği `AbortController` ile kesilir. İptal edilen ses backend'e gitmez.
- (2) İzin penceresi açıkken sayfa kapanırsa sonradan gelen stream'in bütün izleri durdurulur ve kayıt başlamaz. Kayıt nesnesi ilk `await`'ten önce ayarlandığı için çift tıklama ikinci kaydı başlatmaz.
- (3) Tüm `/api/v1/voice/*` istekleri `cache: "no-store"`. `ListenButton` çıkışta oynatmayı durdurur, `src`'yi kaldırır, blob URL'yi `revokeObjectURL` ile bırakır; indirme sürerken çıkılırsa istek iptal edilir ve URL hiç oluşmaz. **Tarihsel düzeltme:** Bu kayıt yazıldığında backend `private, max-age=3600` döndürüyordu; PR #31 merge edildi ve güncel backend başarılı voice yanıtlarında `Cache-Control: no-store` kullanıyor (A'nın aşağıdaki kaydı).
- (4) Ses uçlarından gelen `401` (`/config`, `/transcribe`, `/speech`) `useSession().handleAuthError`'a gider; `/config` artık 401'i yutup düğmeleri sessizce gizlemiyor.
- (5) `429` `Retry-After`: mikrofon düğmesi süre dolana kadar pasif ve kalan süreyi gösteriyor ("35 sn"), uyarıda "… 35 sn sonra tekrar deneyebilirsin." yazıyor; "Dinle" de pasif ve yanında kalan süre var. Ses etiketi her durumda görünür kalıyor.
- (6) `MediaRecorder` yoksa mikrofon izni hiç istenmez ve açıklama gösterilir; `new MediaRecorder()` ya da `start()` hata verirse stream izleri durdurulur.
- (7) Testler: `components/voice-controls.test.tsx` (jsdom + Testing Library, sahte MediaRecorder/mikrofon; 13 test) ve `lib/voice.test.ts` ek testleri. Yeni dev bağımlılıkları: `jsdom`, `@testing-library/react`, `@testing-library/dom` (yeni audit uyarısı yok; `--omit=dev` 0). Her korumayı tek tek kaldırınca ilgili test kırılıyor (mutation kontrolü yapıldı). Kontroller: `npm ci`, lint, `next typegen` + `tsc`, `npm test` 76/76, `npm run build`.
- Tarayıcı entegrasyonu (yerel, #31 backend'i + bu dal, gerçek Keycloak oturumu, Chrome sahte mikrofonu ile Piper'ın genel Türkçe sesinden üretilmiş sentetik soru; gerçek mikrofon ve hoca sesi yok; Whisper `tiny`, `VOICE_REQUESTS_PER_MINUTE=3`): 13/13 — iptal → 0 yükleme ve mikrofon serbest; kaydı bitir → 1 yükleme, metin kutuda; Dinle → `/speech` 200 ve oynatma, etiket görünür; kayıt sırasında sayfadan çıkış → 0 yükleme ve mikrofon serbest; 3. istekten sonra `429` → düğme pasif, geri sayım, süre dolunca yeniden aktif.

### Handoff — 2026-11-08 / Developer A — #31, ses sözleşmesi taslağı (#36) bulguları
- Rol kontrolü artık sağlayıcı aramasından önce: ses kapalıyken öğrenci olmayan çağıran 503 değil 403 alır. Sıra: 401 → 403 → 429 → 503 → içerik/sahiplik.
- Ses yanıtları (`config`, `transcribe`, `speech`) `Cache-Control: no-store` döner; önceki `private, max-age=3600` kaldırıldı (taslak §5 önerisi).
- Değişmeyen, A-B-C kararı bekleyen: kararlı hata kodları, model zaman aşımı, çok süreçli kota, isteğe bağlı ses kilidi (`requirements-voice.lock`, B'nin önerdiği gibi #31 merge sonrası).
### Handoff — 2026-11-06 / Developer A — Cevap geri bildirimi (öneri, onay bekliyor)
- Branch: `feature/answer-feedback-v2`, güncel `main` tabanlı, taslak PR. #18'in backend kısmı temiz olarak yeniden kuruldu; #18 yalnız kaynak.
- Sözleşme değişikliği (A-B-C onayı gerekli): `PUT /api/v1/tutor/messages/{id}/feedback` ve `MessageRead.feedback`. Mevcut alanlar ve davranışlar değişmez.
- Migration: `0006_message_feedback` (`0005_content` sonrası).
- `get_completed_answer` #31'de de aynı metinle var; hangisi önce merge edilirse diğeri güncellenir.
- UI bu dalda yok; onaydan sonra C ile.
- 2026-11-08 ek: 👍/👎 arayüzü (`frontend/components/tutor-chat.tsx`, `frontend/lib/tutor.ts::rateAnswer`) eklendi; oy hemen görünür, sunucu reddederse geri alınır. lint, tip denetimi, 56 test ve build temiz. Tarayıcıda uçtan uca denenmedi (deneme oturumu yarıda kaldı). Sözleşme onayı gelmeden merge edilmemeli.
- 2026-12-06 ek: güncel `main` (`3482a27`) birleştirildi. Çakışmalar: `docs/decisions.md` (K20 demo + K21 geri bildirim birlikte), `handover.md` (iki taraf korundu), `frontend/components/tutor-chat.tsx` (👍/👎 ile #33'ün "Dinle" düğmesi aynı cevapta birlikte; `ChatItem.serverId` iki kez tanımlanmıştı, tek kaldı). Davranış değişmedi. İzole PostgreSQL'de `0005` ↔ `0006` upgrade → downgrade → upgrade, `alembic check` temiz, tek head; tam backend `288 passed, 0 skipped`. Frontend: lint, `tsc`, `npm test` 80/80, `npm run build` temiz. Tarayıcıda uçtan uca denenmedi. Sözleşme onayı (A-B-C) hâlâ bekliyor; C'nin alanındaki `tutor-chat.tsx` değişikliği için C'nin onayı da gerekli.

### Handoff — 2026-11-08 / Developer B — PR #32 preflight sırası ve main senkronizasyonu
- Branch: `fix/demo-setup-final-integration`, başlangıç `origin/feature/demo-setup` (`5bbeb20`); `origin/main` (`a709202`) normal merge ile alındı. PR #32'nin kaynak branch'i değiştirilmedi.
- Güvenlik düzeltmesi: `scripts/demo.sh` artık `.env.demo` için `demo_preflight.py plan` çağrısını her çalıştırmada Compose işlemlerinden önce yapıyor; plan başarısızsa log dizini, Compose `up`, verify, migration veya seed başlamıyor. Proje adı yalnız başarılı plan sonrasında Compose çağrısında kullanılıyor.
- `demo_preflight.py plan`, yapılandırmayı önce doğruluyor. Yeni kurulumda portları ve aynı adlı eski volume'u kontrol ediyor; mevcut Compose kaynaklarını ancak servis kümesi tam ise ve `verify_running_target` DB cluster/volume/container kimliği ile Keycloak issuer'ını doğrularsa yeniden kullanıyor. Kısmi kaynak veya doğrulanamayan volume fail-closed reddediliyor. Seeder, belge atama, kullanıcı ve ders sahipliği koduna dokunulmadı.
- Çakışmalar elle çözüldü: `.gitignore`'da `.demo-logs/`, `.playwright-mcp/` ve `backend/models/` kuralları korundu; `docs/decisions.md` K19 ses ve K20 demo kararlarını birlikte tuttu; `handover.md` içindeki A/B/C geçmişi ile PR #31/#33, #35, #37 ve demo kayıtları korundu. API/migration değişikliği yok.
- Değiştirilen B kapsamı: `scripts/demo.sh`, `backend/scripts/demo_preflight.py`, `backend/tests/test_demo_preflight.py`, `.gitignore`, `docs/decisions.md`, bu kayıtla `handover.md`.
- Doğrulama: demo/preflight/seeder odaklı testler `33 passed, 1 skipped` (tek skip izole `COURSE_TEST_DATABASE_URL` isteyen seeder entegrasyon testi). Tam backend `164 passed, 97 skipped, 3 failed`; DB gerektiren testler izole DB sağlanmadığı için atlandı. Üç mevcut `demo_env` testi Windows PATH/Unix yol/symlink ortam varsayımları nedeniyle başarısız; bu dosyalar bu değişiklikte düzenlenmedi. `bash -n scripts/demo.sh`, `compileall` ve `git diff --check` başarılı. Geliştirme DB'si, Keycloak ve Docker volume'ları kullanılmadı; `demo.sh`, migration ve seeder çalıştırılmadı.
- Bekleyen: Linux CI'da yeni branch doğrulanmalı. Bu branch yalnız PR #32 tabanına PR olarak açılmalı; `main`'e doğrudan merge edilmemeli.
### Handoff — 2026-11-08 / Developer A — Ses klonuna hazırlık (motor seçilmedi)
- Branch: `feature/voice-clone-ready`, `feature/voice-backend` (#31) üzerine; #31'e bağlı.
- Eklenen: `backend/app/voice/consent.py` (yazılı rıza kaydı, her cevapta yeniden okunur), `backend/app/voice/clone.py` (`VoiceCloneEngine` arayüzü, `ClonedVoiceTTS`, motor kaydı boş), `backend/scripts/voice_dataset.py` (kayıt kalite kontrolü + eğitim seti), `docs/voice-clone.md` (kayıtlar gelince adım adım), testler.
- Değişen: `backend/app/core/config.py` (`voice_clone_engine`, `voice_clone_consent_file`), `backend/app/main.py` (`clone` sağlayıcısı; rıza ya da motor yoksa ses hiç açılmaz), `.env.example`, `.gitignore` (`voice-data/`), `docs/decisions.md` (K22).
- API ve sözleşme değişmedi; `voice_label` artık klon seste rıza kaydındaki adı taşır.
- Doğrulama: tam backend paketi `272 passed`; kayıt aracı gerçek Piper sesi ve gerçek Whisper ile denendi (2 klip, metin + WAV). Hoca'nın kaydıyla denenmedi; eşikler ilk kayıtlarda ayarlanabilir.
- Bekleyen (insan kararı): yazılı rıza, kayıtlar, motor seçimi (ücret/lisans/KVKK).
- 2026-12-06 ek: güncel `main` (`2197848`; #34 geri bildirim, #44/#45 quiz dahil) birleştirildi. Çakışmalar yalnız `docs/decisions.md` (K21 geri bildirim + K22 ses klonu birlikte) ve `handover.md` (iki taraf korundu). Kod çakışması yok, davranış değişmedi. İzole PostgreSQL'de tam backend `332 passed, 0 skipped`; `0005` ↔ head downgrade → upgrade ve `alembic check` temiz, tek head (`d541d1a75f90`). Frontend `main` ile birebir aynı.

### Handoff — 2026-11-08 / Developer A — Gemini anahtarı bağlantı kontrolü, `demo_env` Windows uyumu
- Branch: `feature/llm-key-check`, güncel `main` tabanlı.
- Eklenen: `backend/scripts/check_llm.py`. `.env` ya da `--env-file ../.env.demo` ile her modeli (birincil, yedekler, arama) küçük bir istekle dener ve durum yazar: çalışıyor, anahtar yok, anahtar geçersiz, kota, model yok, ulaşılamıyor, süre doldu. Anahtarı ve sağlayıcının hata metnini hiç basmaz; Gemini hataları anahtarlı URL'yi içerebilir. README'ye "Gemini anahtarını bağlama" adımları eklendi.
- Denendi: Developer A makinesinde `flash`, `flash-lite`, yerel `gemma3:4b` ve `bge-m3`'ün dördü de "çalışıyor".
- Windows: B'nin #39 kaydında düşen üç `demo_env` testi düzeltildi; testlerde Unix yol varsayımı kalmadı, sembolik bağ izni yoksa ilgili test atlanıyor. `demo_env.py` artık Windows'un gerektirdiği `SYSTEMROOT`, `TEMP`, `USERPROFILE` gibi değişkenleri de alt sürece aktarıyor; aksi halde Python Windows'ta başlamazdı. Windows'ta çalıştırılmadı; B'nin doğrulaması gerekiyor.
- API, sözleşme, migration değişmedi.

#### Action Required (Developer A'dan): Developer A / B / C — Gemini anahtarı
Gemini bağlantısı hazır; her geliştirici kendi makinesinde bağlamalı:
1. https://aistudio.google.com/apikey adresinden kendi anahtarını alın. Ortak anahtar kullanılmaz.
2. Repo kökündeki `.env` dosyasına (sınıf demosu için `.env.demo`) `LLM_API_KEY=...` yazın. İki dosya da Git'te yok sayılır.
3. Deneyin: `cd backend && .venv/bin/python scripts/check_llm.py` (Windows: `.venv\Scripts\python scripts\check_llm.py`; demo için `--env-file ../.env.demo`). Birincil model "çalışıyor" yazmalı. Komut anahtarı ya da sağlayıcının hata metnini göstermez.
4. Anahtarı mesajla, PR'da, Git'te ya da ekran görüntüsünde paylaşmayın. Sızdığından şüphelenirseniz AI Studio'da silip yenisini alın.
5. Ücretsiz katmanda `gemini-3.5-flash` günde yaklaşık 20 istek; dolunca cevaplar `flash-lite`'tan gelir. Gerçek öğrenci verisi göndermeden önce kurumun KVKK onayı gerekir.

### Handoff — 2026-12-05 / Developer B — Quiz, ödev ve ilerleme M0 sözleşme taslakları
- Güncel `origin/main` doğrulandı (`3482a27`); dokümantasyon hazırlığı bu tabandan `docs/learning-assessment-contracts-m0` dalında ayrı worktree'de yapıldı. Ana checkout ve untracked `architecture.pdf` değiştirilmedi.
- Yalnızca `docs/contracts/quiz.md`, `docs/contracts/assignments.md`, `docs/contracts/progress.md` eklendi; üçü de `DRAFT / NOT APPROVED` olarak işaretli. Runtime kodu, frontend, mevcut Tutor sözleşmesi, migration veya demo ortamı değiştirilmedi.
- Quiz taslağı iki modu kapsar: öğrenci isteğiyle ders materyaline dayalı AI practice quiz (5/10/20 soru; easy/medium/hard; dört seçenekli single-select MCQ; geçerli aynı-ders kaynakları zorunlu) ve öğretmenin hazırladığı/onayladığı, deneme sınırı ile cevap görünürlüğünü belirlediği resmi quiz. Cevap anahtarı submit öncesi gizli; skor backend'de hesaplanır; idempotent submit, deneme snapshot'ı, practice/official ayrımı ve öğretmen onayı yazılıdır.
- Ödev taslağı metin tabanlı başlangıç, rubric puanlama, yalnız öğretmen onayıyla kesinleşen final not ve açıkça final olmayan opsiyonel AI önerisi sınırlarını tanımlar. İlerleme taslağı quiz/ödev kayıtlarından türetilen, öğrenciye kendi verisi ve öğretmene yalnız sahibi olduğu ders verisi döndüren, practice sonuçlarını resmi notlardan ayıran salt-okunur API önerir.
- Mevcut main'de quiz/ödev/ilerleme router'ı, modeli veya migration'ı yok. `docs/decisions.md` bu işleri tarihsel olarak ertelenmiş kaydediyor; bu yeni ürün kararı ortak karar kaydında ekipçe güncellenmeli, geçmiş kayıt silinmemeli.
- Migration riski: açık Draft PR #34, `0006_message_feedback` revizyonunu `0005_content` üzerine ekliyor. #34 main'e merged değil; quiz/ödev migration'ı başlamadan önce merge sırası/revision zinciri koordine edilmeli, paralel Alembic head oluşturulmamalı.
- A/B/C incelemesi gerekenler: A'nın mevcut TutorProvider'ından ayrı ve tipli quiz üretim arayüzü, RAG kaynak doğrulama ve async/timeout semantiği; C ile quiz cevap görünürlüğü, polling, progress pagination ve grade-release UI; A/B ile AI ödev değerlendirmesinin kapsamı ve veri sınırları. Öğretmen quiz timer/close, resubmission/late policy, grade weighting/aggregation, progress roster kimlik alanları da açık.
- Doğrulama: yalnız dokümantasyon değiştiği için backend/frontend testleri çalıştırılmadı. `git diff --check` (handover), üç yeni belgenin trailing-whitespace kontrolü, beklenen dört dosyalık kapsam kontrolü ve secret-pattern taraması başarılı.

### Handoff — 2026-12-06 / Developer B — M1 Quiz backend hazırlığı
- Güncel `origin/main` (`3482a27`) tabanlı ayrı `feature/quiz-backend-m1` worktree'si kullanıldı. PR #41 halen açık/onaysız sözleşme taslağı; kod uçları bu taslaktaki teacher quiz ve attempt yollarını uygular. PR #34 halen açık Draft/dirty; dalında `0006_message_feedback` (`0005_content` sonrası) var.
- Yeni `backend/app/quizzes/` modülü: SQLAlchemy quiz/question/option/source/attempt/answer modelleri, Pydantic request/response şemaları, servis ve router. Teacher taslak oluşturma/listeleme/okuma/güncelleme/yayınlama/arşivleme; öğrenci attempt başlatma, cevap kaydetme, gönderme ve sonuç okuma; öğretmenin resmi sonuç listesi eklendi. Quiz modeli `teacher`/`practice` ayrımını ve gelecekteki AI soru kökeni/onay/kaynak alanlarını destekler; AI üretimi/RAG entegrasyonu yoktur.
- Auth `current_user` ve verified `sub`→yerel kullanıcı çözümlemesi kullanılır; ders/Enrollment erişimi mevcut `courses.service.get_course` üzerinden doğrulanır. Deneme limiti quiz satır kilidiyle atomik kontrol edilir; quiz yayımlandıktan sonra içerik değişmez; doğru cevap yalnız öğretmen şemalarında veya öğrenci için izin verilen submit-sonrası cevap görünürlüğünde döner. Tutor/RAG uçları değişmedi.
- API router kaydı, quiz path'leri için `application/problem+json` hata eşlemesi ve Alembic metadata model importu eklendi. **Migration eklenmedi**: PR #34'ün `0006` kararı çözülene kadar quiz migration'ı/CI `alembic check` tamamlanmış sayılamaz. Quiz tabloları migration gelene kadar gerçek DB'de yoktur; bu branch tek başına deploy edilemez.
- Testler: yeni quiz testlerinde DB'siz doğrulamalar `4 passed`, PostgreSQL entegrasyonları `6 skipped` (COURSE_TEST_DATABASE_URL yok). Tüm backend: `183 passed, 104 skipped`; DB-bağımlı suite test DB yokluğundan, Windows symlink testi ortam izninden atlandı. Compileall ve OpenAPI üretimi (9 quiz path'i, 6 quiz tablosu metadata'da) başarılı. Çalışan WSL demo, PostgreSQL/Keycloak ve Docker volume'ları kullanılmadı.
- Bekleyen: A/C ile PR #41’in ortak API/onay kararları; PR #34 migration sırası. İzole PostgreSQL üzerinde quiz entegrasyon testleri ve Alembic migration up/down doğrulanmadan M1 merge-ready değildir. Kod henüz commit/push edilmedi.

### Handoff — 2026-12-06 / Developer B — PR #34 sonrası Quiz migration doğrulaması
- `origin/main` güncellendi: PR #34 merge commit `8868e65`; M1 worktree'sine normal merge, commit oluşturmadan hazırlandı. A/B/C kayıtları ve M1 değişiklikleri korundu; merge conflict oluşmadı.
- Güncel Alembic parent `0006_message_feedback` (`0005_content` sonrası). Quiz migration `2523e3a73c03` bu revision'a bağlanır ve altı tabloyu oluşturur: `quizzes`, `quiz_questions`, `quiz_options`, `quiz_question_sources`, `quiz_attempts`, `quiz_attempt_answers`. Quiz cevap tablosundaki gereksiz, bileşik primary key ile yinelenen unique constraint kaldırıldı; benzersizlik primary key ile sağlanır.
- Doğrulama yalnızca loopback'e bağlı, tmpfs kullanan disposable PostgreSQL/pgvector test DB'sinde yapıldı: upgrade → downgrade → upgrade, `alembic check` ve tek Alembic head başarılı. Quiz testleri `10 passed`; tam backend `297 passed, 0 failed, 1 skipped` (Windows'ta symlink izni gerektiren `test_demo_env.py`), 14 uyarı.
- PR #41 açık ve CI başarılı; review kararı yok. PR #41 sözleşmesindeki AI practice üretimi bu M1 kapsamına dahil değildir; AI provider/kaynak doğrulaması ve ortak sözleşme kararları hâlâ koordinasyon gerektirir.
- Değişiklikler commit/push edilmedi. Migration ve testler izole edildi; geliştirme ve çalışan WSL demo kaynakları kullanılmadı.
- Merge follow-up: `f9ed9e6` normal merge commit'i oluşturuldu (`origin/main` `8868e65`); index çatışmasızdı ve geçici stash yedeği korundu. M1 uygulama/migration/test değişiklikleri ayrı, commit edilmemiş durumda; push veya PR oluşturulmadı.

### Handoff — 2026-12-06 / Developer B — PR #41 Quiz sözleşmesinin M1 ile hizalanması
- PR #41 head `0a4f443` ve PR #43 head `1161b0f` doğrulandı; iki PR açık, backend/frontend CI kontrolleri başarılı ve GitHub merge conflict bildirmiyor. PR #43, `origin/main` güncelini içeriyor.
- Yalnız `docs/contracts/quiz.md` M1 uygulamasıyla hizalandı: opsiyonel timezone-aware `opens_at`/`closes_at`, tarih yoksa zaman kısıtı olmaması, `after_close` için `closes_at` zorunluluğu, `opens_at < closes_at`, `limit`/`offset` varsayılan ve sınırları, attempt varsayılanı `1` ve üst sınırı `100`, cevap görünürlüğü kuralları.
- AI practice quiz üretimi ve AI sorularını resmi quiz'e alma akışı M1.5 için ayrıldı; PR #43'te uygulanmadığı açıkça belirtildi. Sözleşme durumu `PROPOSED — NOT APPROVED` olarak kaldı; A/B/C onayı gerektiren kararlar listelendi. Quiz migration parent bilgisi güncel zincire göre `0006_message_feedback` / M1 revision `2523e3a73c03` olarak düzeltildi.
- Assignment/progress sözleşmeleri ve önceki Developer A/B/C handover kayıtları korunmuştur. Uygulama kodu, migration, PR #43 ve çalışan WSL demo değiştirilmedi.
- Doğrulama: dokümantasyon kapsamı dışında test çalıştırılmadı. `git diff --check`, diff-scope ve secret-pattern kontrolleri tamamlandı.

### Handoff — 2026-12-06 / Developer B — M1.5 AI practice quiz (hazırlanıyor)
- `feature/ai-practice-quiz-m15` ayrı worktree'de güncel `origin/main` (`c14bd8a`) üzerinden başlatıldı; PR #41 ve #43 merge ancestry ile doğrulandı. Ana checkout, diğer worktree'ler ve çalışan WSL demo değiştirilmedi.
- M1.5 için öğrenciye özel `POST /api/v1/courses/{course_id}/practice-quizzes`, listeleme ve detay uçları eklendi. Öğrenci kimliği doğrulanmış Keycloak `sub` üzerinden çözülür ve seçili kurs için Enrollment zorunludur. M1'in `practice` Quiz/Attempt ve backend puanlama modeli yeniden kullanılır; uygulama AI üretimini öğretmen quiz/sonuçlarından ayırır.
- Üretim `content.service.search` ile exact course ID/embedding modelinde yapılır; yalnız aktif aynı-kurs chunk'ları bağlama alınır. `llm.gateway.complete` mevcut Tutor model/gateway ayarlarını kullanır; Tutor HTTP API çağrılmaz. Çıktı extra-forbid Pydantic şemalarıyla doğrulanır (5/10/20 MCQ, dört seçenek, tek doğru, istenen topic/difficulty). Her soru retrieval içindeki document/chunk'a ve içeriğinde geçen kanıt alıntısına bağlanır; yanıt kaynağı başlık/sayfayı DB'den alır. Geçerli ID tek başına olgusal doğruluk kanıtı değildir; semantik kalite sınırlaması A/C incelemesine açık.
- `client_request_id` için Quiz satırında kalıcı rezervasyon/hash/state eklendi; hash kursu da kapsar. Aynı kurs ve eş parametreli başarı replay'i `200`, ilk yanıt `201`, anahtar/parametre/kurs uyuşmazlığı `409`. Belirsiz provider sonucu, timeout, genel provider hatası ve geçersiz model çıktısı terminaldir ve tekrar üretmez; yalnız gateway'in açık `LLMRateLimited` hatası Retry-After ile güvenli aynı-ID retry alır. Aynı isteğin eşzamanlı çalışan kopyası yeni üretim yapmaz.
- M1 practice quiz erişimi yalnız talep eden kayıtlı öğrenciye sınırlandı; attempt sahibi dışında erişim kapalı; öğretmen resmi attempt listesine practice attempt dahil edilmez. Teacher quiz akışlarının yetkileri korunur. Migration `d541d1a75f90` M1 quiz revision `2523e3a73c03` sonrasına bağlandı; schema/state/hash/idempotency ve soru topic/difficulty alanlarını ekler.
- Değişiklikler: `backend/app/quizzes/{models.py,schemas.py,practice.py,router.py,service.py}`, `backend/app/main.py`, `backend/migrations/versions/d541d1a75f90_add_ai_practice_quiz_generation.py`, `backend/tests/test_quizzes.py`, `docs/contracts/quiz.md`, bu Developer B girdisi.
- Tam backend doğrulaması: `306 passed, 0 failed, 1 skipped` (Windows symlink izni gerektiren `tests/test_demo_env.py:79`); 14 mevcut Pydantic/LiteLLM TypedDict uyarısı. Final güvenlik incelemesinde retrieved PDF içeriklerinin talimat değil güvenilmeyen kaynak verisi olduğu model sistem promptunda açıkça belirtildi; bu savunma için entegrasyon testi eklendi. Son M1.5 odak testi düzeltme sonrası `9 passed`. Alembic upgrade → downgrade → upgrade, `alembic check` ve `alembic heads` başarılı; tek head `d541d1a75f90`. `git diff --check`, secret-pattern ve conflict-marker kontrolleri temiz. Ruff bu venv içinde kurulu olmadığından çalıştırılmadı; compileall geçti. Gerçek Gemini/instructor verisi kullanılmadı; model/retrieval mockları ve sentetik chunk kullanıldı. Hiçbir değişiklik commit/push/merge edilmedi.
- Developer A/B/C onayı gerekenler: mevcut `llm.gateway.complete(task="tutor")` üzerinden quiz üretimi ve model sıcaklığı (gateway şu anda yalnız Tutor model ayarını seçiyor); retrieval benzerlik/context eşiği; kanıt alıntısının grounding doğrulaması; senkron endpoint timeout ve hata/retry semantiği; practice quiz'in sınav cevap görünürlüğü. C için endpoint örneği `docs/contracts/quiz.md` M1.5 bölümüne eklendi; frontend bu PR'de yok.
### Handoff — 2026-12-06 / Developer B — M1.5 pratik quiz frontend hazırlığı
- Güncel `origin/main` (`c14bd8a`) tabanlı ayrı `codex/quiz-frontend-m15` worktree'sinde öğrenci ders Quiz sekmesi ve gerçek API istemcisi hazırlandı. PR #44 (`feature/ai-practice-quiz-m15`) halen Draft/açık olduğundan bu frontend değişiklikleri API'si onaylanan/merge edilen zamana kadar bağımlıdır; PR #27'nin mock ekranları veya dalı değiştirilmedi.
- Eklendi: `frontend/app/ders/[courseId]/quiz/page.tsx`, ders kabuğunda Quiz sekmesi, `frontend/components/practice-quiz.tsx` ve `frontend/lib/quizzes.ts`. Course-scoped PR #44 generation/list/detail yolları ile M1 attempt start, answer save ve submit uçları kullanılır. 201/200 başarıları ayrıştırmadan kabul edilir; üretim otomatik tekrar edilmez. Yalnız `retryable` veya ağ belirsizliğinde aynı `client_request_id` ile kullanıcı başlatmalı tekrar ve varsa `Retry-After` geri sayımı sunulur. Cevap anahtarı/ açıklamalar quiz oluşturma ve attempt öncesi gösterilmez; sonuç ekranı backend'in submit sonrası izin verdiği alanları gösterir. Practice sonucu resmi not olmadığı açıkça belirtilir.
- UI testleri `frontend/components/practice-quiz.test.tsx` ve API istemci testleri `frontend/lib/quizzes.test.ts`; test için `@testing-library/user-event` dev bağımlılığı eklendi. Mevcut React Testing Library ve jsdom sürümleri korundu. `npm ci`, lint, `next typegen`, `tsc --noEmit`, frontend testi `92/92`, production build ve `npm audit --omit=dev` (0 bulgu) başarılı. Tam `npm audit` mevcut lock'taki dev araçlarından 8 bulgu bildirdi (7 moderate, 1 critical; eklenen user-event paketi bulgu kaynağı değil).
- Gerçek Gemini isteği, gerçek tarayıcı/Keycloak akışı ve API entegrasyon testi yapılmadı; UI ve API istemcisi testleri mock backend kullanır. Uygulama kodu backend'e, RAG/Tutor'a, sese, migration'a, DB'ye veya WSL demo'ya dokunmadı. PR #44 merge edilmeden bu frontend'i main'e entegre etmeyin; A/B ile API hata/yeniden deneme kararları, C ile ekran incelemesi ve PR #44'e karşı uyum doğrulaması gerekir. Değişiklikler henüz commit/push edilmedi.

### Handoff — 2026-12-06 / Developer B — PR #44 sonrası Quiz frontend entegrasyonu
- PR #44 `1b6d81c` merge commit'iyle `main`'e alındı. `codex/quiz-frontend-m15` worktree'si `origin/main` (`c14bd8a`) üzerinden normal fast-forward ile güncellendi; handover çatışmasında M1.5 backend ve önceki frontend hazırlık kayıtlarının ikisi de korundu. Çalışan WSL demo, PR #27 ve diğer geliştirici dalları değiştirilmedi.
- Quiz UI gerçek M1.5 course-scoped generation/list/detail ve M1 attempt start/answer/submit yollarına bağlanır. Backend doğrulanmış Keycloak subject/rol/enrollment/ownership kontrollerini uygular. İlk üretim `201`, replay `200`; `409` gövdesindeki `retryable` ve `Retry-After` UI'da değerlendirilir. Üretim otomatik tekrarlanmaz; belirsiz ağ veya retryable hata için aynı `client_request_id` yalnız kullanıcı eylemiyle kullanılır. M1 attempt cevabında `topic`/`difficulty` bulunmadığı doğrulanıp frontend tipi düzeltildi; generation/list/detail modeliyle attempt modeli ayrıdır. Üretim/list/detail cevap anahtarı içermez; puan ve izinli açıklama yalnız submit cevabından görüntülenir.
- Değişiklik kapsamı: ders Quiz sekmesi ve route, pratik quiz bileşeni/API istemcisi/testleri, ortak `ApiError.retryable` ayrıştırması, test için `@testing-library/user-event` dev bağımlılığı ve bu handover kaydı. Backend, migration, Keycloak, Tutor/RAG, ses ve demo kodu değişmedi.
- Doğrulama: `npm ci`, lint, Next `typegen`, `tsc --noEmit`, frontend testleri `92 passed`, production build ve `npm audit --omit=dev` (0 bulgu) başarılı. Tam audit 7 orta ve 1 kritik dev-tool bulgusu bildirdi; lock diff'i yalnız `user-event` ekledi. `git diff --check`/secret/scope kontrolü PR öncesi yapıldı. Gemini, gerçek browser/Keycloak ve canlı backend E2E yapılmadı; testler mock backend kullandı.
- Bekleyen: frontend PR CI sonucu açıldıktan sonra doğrulanmalı; gerçek öğrenci Keycloak oturumu ve kayıtlı dersle tarayıcı smoke testi hâlâ gerekli. M1.5 API sözleşmesi main'deki `docs/contracts/quiz.md` içinde halen taslak/proposed olarak işaretli; route ve şemalar merged backend koduyla eşleştirildi, doküman bu frontend değişikliğinde değiştirilmedi. Değişiklikler commit/push aşamasına getirildi.

### Handoff — 2026-12-06 / Developer A — Hoca'nın konuşan avatarı (aşama 3b, SadTalker)
- Branch: `feature/twin-avatar`, `feature/voice-clone-ready` (#38) üzerine; #38'e bağlı (rıza modülünü kullanır). Hoca'nın imzalı rızası olduğu Developer A'ya bildirildi; kayıtta `twin_video` kapsamı bulunmalı.
- Eklenen: `backend/app/twin/` (`ports.py` `TalkingHeadEngine`; `consented.py` her videoda rıza + etiket; `sadtalker.py` ayrı Python ortamında süreç olarak SadTalker, tek seferde bir video; `setup.py`; `router.py`), `backend/tests/test_twin.py`, `docs/twin-avatar.md` (Windows + RTX 4060 kurulumu, ayarlar, API).
- Yeni uçlar (öğrenci rolü; sıra 401 → 403 → 429 → 503 → 404): `GET /api/v1/twin/config`, `GET /api/v1/twin/messages/{id}/video` (`video/mp4`, `no-store`, `X-Twin-Truncated`). Mevcut tutor ve ses sözleşmeleri değişmedi; migration yok; yeni Python bağımlılığı yok (SadTalker kendi ortamında).
- Değişen paylaşılan dosyalar (B için işaretli, küçük ve geriye uyumlu): `backend/app/api/router.py` (twin router kaydı), `backend/app/main.py` (`TWIN_PROVIDER` ile başlatma; eksik ayar ya da rıza → `twin_disabled` uyarısı, avatar kapalı), `backend/app/core/config.py` (`twin_*`), `.env.example`, `.gitignore` (`twin-data/`), `docs/decisions.md` (K23).
- Arayüz (Developer C'nin alanı, C'nin onayı gerekli): tamamlanmış cevabın altında "Videolu dinle". Eklenen `frontend/lib/twin.ts`, `frontend/components/twin-video.tsx` ve testleri; değişen `frontend/components/tutor-chat.tsx` (yalnız `twinConfig` yüklemesi ve düğme) ile `voice-controls.tsx` (`useCountdown` export). Video hazırlanırken "İptal" var, sayfadan çıkışta istek kesilir ve video bellekten bırakılır; iki etiket videonun altında hep görünür; 429'da geri sayım, 401 oturum akışına gider. Yeni bağımlılık yok.
- Ölçüm: SadTalker M2 CPU'da 12 sn'lik ses için 30 dk'yı aştı, bitmeden durduruldu. Avatar GPU'lu Windows dizüstünde (RTX 4060, 8 GB) çalışacak; ilk GPU ölçümü `docs/twin-avatar.md` §1'e yazılacak.
- Doğrulama: izole PostgreSQL'de tam backend `313 passed, 0 skipped`. Frontend: lint, `tsc`, `npm test` 95/95, `npm run build` temiz. Tarayıcıda gerçek avatarla denenmedi (GPU makinesinde yapılacak). SadTalker adaptörü testlerde gerçek bir süreçle (sahte `inference.py`) denendi: bayraklar, hata, zaman aşımı, video yok. Gerçek SadTalker portalın içinden henüz çalıştırılmadı.
- Bekleyen: GPU makinesinde kurulum ve ölçüm, Hoca'nın daha yüksek çözünürlüklü portresi, Hoca'nın örnek videoları onaylaması, canlıda geri çekme denemesi. Akışlı/arka plan iş sürümü (mimari §10.3, ilk görüntü < 3 sn) sonraki adım.
- 2026-12-06 ek (GPU ölçümlerinden sonra): RTX 4060'ta ilk varsayılan (`full` + `gfpgan` + 600 karakter) uzun cevapta 489 sn sürüp 300 sn zaman aşımını aştı (ölçümler: `docs/twin-avatar.md` §4, `docs/windows-gpu-kurulum-gunlugu.md`). Developer A kararıyla varsayılan `crop`, enhancer yok, `TWIN_MAX_CHARS=300` oldu (~1,5 dk). `TWIN_SADTALKER_ENHANCER=none` artık yüz iyileştirmeyi kapatıyor (önceden SadTalker'a "none" diye gider ve her video başarısız olurdu). Arayüzde bekleme metni "1-3 dk sürebilir" oldu; `twin-video.test.tsx`'te ilk durum mesajını yakalayıp ara sıra düşen test düzeltildi. Değişen: `backend/app/core/config.py`, `backend/app/twin/{sadtalker,setup}.py`, `backend/tests/test_twin.py`, `.env.example`, `docs/twin-avatar.md`, `frontend/components/twin-video{,.test}.tsx`. API ve sözleşme değişmedi. Backend `221 passed, 98 skipped` (DB'siz), frontend 95/95.
- **Ek — 2026-12-06 / Developer A — GPU makinesi (Windows 11, RTX 4060 8 GB) kurulumu ve uçtan uca deneme.** Adım adım kayıt: `docs/windows-gpu-kurulum-gunlugu.md`; ölçümler: `docs/twin-avatar.md` §1 ve §4.
  - Avatar portalın içinden çalıştı: öğrenci girişi → tutor cevabı → "Videolu dinle" → video oynadı. Rıza geri çekme denendi: `withdrawn_on` yazılınca yeniden başlatmadan video reddedildi (`TwinUnavailable`, SadTalker hiç başlamadı), geri alınınca yine çalıştı.
  - Ölçüm (`--size 256 --still`): 7,5 sn ses için crop + enhancer yok 56 sn, crop + gfpgan 110 sn; 611 karakter (37,7 sn ses) için 192 sn / **489 sn**. Varsayılan `full` + `gfpgan` + `TWIN_MAX_CHARS=600` + 300 sn bu GPU'da uzun cevapta zaman aşımına düşer. Seçilen yerel ayar: `TWIN_SADTALKER_PREPROCESS=crop`, `TWIN_SADTALKER_ENHANCER=` (kapalı). `--batch_size` 8/16 daha yavaş (VRAM doluyor); 2 en iyisi. Sürenin ~yarısı her videoda SadTalker'ın modelleri yeniden yüklemesi; kalıcı bir SadTalker süreci ~30 sn kazandırır (sonraki adım, şimdilik yapılmadı).
  - Portre: 385×519 sürüm kullanılıyor, GFPGAN ile bir kez 2x netleştirildi (`twin-data/`, Git dışında); video süresine etkisi yok, görüntü belirgin biçimde net. Hoca'nın yüksek çözünürlüklü, tam karşıdan fotoğrafı hâlâ bekleniyor.
  - Kod düzeltmesi `a35bfcd`: `backend/scripts/demo_env.py` alt süreçlere Windows'un zorunlu değişkenlerini (`SYSTEMROOT`, `TEMP`, `APPDATA`, `COMSPEC` …) aktarmıyordu; sınıf demosu Windows'ta backend'i başlatamazdı. Testler yoldan bağımsız yapıldı.
  - Doğrulama (Windows): izole PostgreSQL (`portal_test`) ile backend **313 passed, 0 skipped**; frontend `npm test` 95/95.
  - Windows notları (B ve kurulum belgesi için): `localhost`'a her TCP bağlantısı ~2 sn sürüyor (önce IPv6 deneniyor); `.env`'de `DATABASE_URL` ve `EMBEDDING_API_BASE` `127.0.0.1` yapıldı, test URL'si de `127.0.0.1` olmalı (aksi hâlde DB testleri ~20 dk sürer). `infra/keycloak/seed-demo-users.sh` Git Bash'te çalışmıyor (`python3` Store kısayolu; `.env`'deki tırnaksız `APP_NAME`): `seed_demo_users.py` venv Python'uyla ve `python-dotenv` ile çalıştırıldı.
  - Yerel LLM ayarı: `gemini-3.5-flash` 2026-12-06'da doğrudan çağrıda 60 sn'de de yanıt vermedi (zaman aşımında yedeğe geçilmediği için öğrenci "Cevap çok uzun sürdü" gördü); `flash-lite` 1,2 sn. Bu makinede `LLM_TUTOR_MODEL=gemini/gemini-3.5-flash-lite`, `flash` yedekte. Teslimden önce yeniden denenecek.
  - Açık: tarayıcıda videonun sesi duyulmadı; backend'in ürettiği MP4'te ses var (H.264 + AAC, ortalama -16 dB) ve `<video>` sessize alınmıyor; Windows/tarayıcı ses ayarı kontrol ediliyor. Dudak senkronu Developer A'nın izlemesiyle değerlendirilecek. `still=true` ile baş neredeyse sabit, yalnız yüz hareket ediyor.
- **Ek — 2026-12-06 gece / Developer A — SadTalker'ı yüklü tutma ve RAG doğrulaması.**
  - Yeni `TWIN_SADTALKER_WORKER` (varsayılan `false`): `true` iken backend açılışta tek bir SadTalker süreci başlatır (`backend/app/twin/sadtalker_worker.py`, SadTalker'ın Python 3.10'unda, portal kodunu import etmez); modeller ve portre bir kez yüklenir, istekler stdin/stdout'ta satır başına JSON ile gider. RTX 4060'ta 7,5 sn ses için 55-62 sn → 34 sn. Çöken ya da takılan süreç öldürülür, sonraki istekte yenisi başlar; stdin kapanınca çıkar, backend zorla kapatıldığında GPU belleğinin boşaldığı denendi. Değişen: `app/twin/sadtalker.py`, `app/twin/setup.py`, `app/core/config.py` (yalnız `twin_*` bloğuna bir alan), `.env.example`, `docs/twin-avatar.md` §5. API, migration ve bağımlılık değişmedi; `main.py`'ye dokunulmadı (ısınma motorun içinde, arka plan iş parçacığında).
  - Testler: `tests/test_twin.py`'ye gerçek süreç olarak çalışan sahte worker ile 7 test (aynı süreçten iki video, hata yanıtı sonrası devam, çökme ve zaman aşımı sonrası yeni süreç, açılamama, eksik betik, varsayılan kapalı). Backend **369 passed** (izole test DB), `test_twin.py` 5 turda kararlı.
  - RAG, gerçek 11 ders PDF'iyle (İngilizce slaytlar, Türkçe sorular) denendi: her dersten bir soruda beklenen ders ilk 6 parçanın içinde 11/11 (6/11 ilk sırada; örtüşen konular, ör. CIA Ders 1 ve 5, kriptografi Ders 6 ve 7), hepsi `RAG_MIN_SIMILARITY` üstünde. Gerçek cevaplar 1-4 sn, kaynaklı; ders dışı soruya "bulamadım". Demo veritabanında kaynak başlıkları konu adlarıyla güncellendi (ör. "Ders 4 - Tehdit Sınıflandırması (STRIDE)").
- **Ek — 2026-12-06 gece / Developer A — Hoca'nın sesi: XTTS-v2 seçildi ve bağlandı.**
  - Karar (Developer A): ses klonu motoru **XTTS-v2, yerel**. Gerekçe: Türkçe, GPU makinesinde çalışıyor, ses (biyometrik veri) dışarı çıkmıyor, kısa kayıttan eğitim yapmadan öğreniyor. Lisans: Coqui Public Model License, yalnız ticari olmayan kullanım. Ayrıntı `docs/voice-clone.md` §4.
  - Eklenen: `backend/app/voice/xtts.py` (`ENGINES["xtts"]`, ayarlarını kendisi okur; `main.py`'ye dokunulmadı), `backend/app/voice/xtts_worker.py` (XTTS ortamında, Python 3.11 + coqui-tts), `backend/app/voice/process_worker.py` (yüklü kalan yardımcı süreç; SadTalker işçisi de artık bunu kullanıyor, davranış aynı), `tests/test_voice_xtts.py` (8 test). Değişen: `app/voice/clone.py` (kayıt), `app/core/config.py` (yalnız ses bloğuna `voice_xtts_*`), `app/twin/sadtalker.py` (ortak sınıfa taşındı), `.env.example`, `docs/voice-clone.md`. API, migration ve backend bağımlılığı değişmedi.
  - Ölçüm (RTX 4060): referans Hoca'nın 98 sn'lik sesli mesajı (temizlenmiş 96 sn). Yüklendikten sonra 8,9 sn ses 4,2 sn'de. Whisper ile kontrol: cümleler anlaşılır; "steganografi" gibi teknik terimlerin telaffuzu zayıf olabilir. İki işçi (XTTS + SadTalker) boşta GPU'da 3,85 GB. Rıza (`tutor_answers`) ve etiket ("Şeref Hoca sesinin yapay zekâyla üretilmiş kopyası") mevcut `ClonedVoiceTTS` ile.
  - Doğrulama: backend **377 passed** (izole test DB). Bekleyen: Hoca'nın sesi ve videoları dinleyip onaylaması; daha uzun ve temiz kayıtla kalite artışı.
### Handoff — 2026-12-06 / Developer B — M1.5 quiz doğrulama tanılaması
- İlk gerçek Gemini denemesinde provider yanıtı alındı, ancak endpoint `502 invalid_generated_quiz` ile sonuçlandı. Mevcut izole E2E kayıtlarında model yanıt metni tutulmadığından geçmiş isteğin JSON, Pydantic şeması, soru sayısı/metadata veya kaynak doğrulamasından hangisinde reddedildiği belirlenemiyor; yeniden canlı istek yapılmadı.
- `backend/app/quizzes/practice.py` doğrulama aşamalarını güvenli yapılandırılmış olaylarla ayıracak şekilde güncellendi. Loglar yalnızca aşama/kategori, izin verilen şema alan yolları ve indeksleri, hata türü kodları ve sayısal sayım içerir; model yanıtı, prompt, soru/kaynak metni, kimlik, token veya ham exception mesajı kaydedilmez. API hata kodu, terminal replay/idempotency ve doğrulama kuralları korunur.
- `backend/tests/test_quiz_generation_diagnostics.py` sentetik yanıtlarla JSON parse, şema alanı sanitizasyonu, soru sayısı, kaynak kimliği, kanıt alıntısı ve başarılı doğrulama tanılamalarını kapsar. `git diff --check` ve Python compileall başarılı; WSL demo backend venv'iyle yalnız DB gerektirmeyen bu 6 test çalıştırıldı ve `6 passed` oldu. Ruff bu ortamda kurulu olmadığından çalıştırılmadı; tam backend paketi ve gerçek model testi yapılmadı.
- Tanılama değişiklikleri `codex/ai-quiz-validation-diagnostics` ayrı worktree'sindedir; commit/push yapılmadı. Bir sonraki canlı Gemini testi için ayrıca açık onay gerekir; gerçek cevap içeriğini loglamadan bu tanılama kaydı alt doğrulama aşamasını gösterecektir.

### Handoff — 2026-12-06 / Developer B — AI Quiz tanılama doğrulaması ve E2E hazırlığı
- Tanılama worktree'si `origin/main` (`2197848e`) tabanındadır. 6 sentetik tanılama testi ve tam backend paketi tekrar çalıştırıldı: `313 passed, 0 failed, 0 skipped` (14 uyarı). İlk suite denemelerindeki test komutu/DB-adı koşulları düzeltildikten sonra son koşu başarılıdır. İzole `siber-demo-ataha-c11f0e3f` PostgreSQL container'ı içinde yeni, benzersiz `portal_demo_test_codex_*` veritabanı kullanıldı; Alembic upgrade, `alembic check` ve tek head doğrulandı; yalnız oluşturulan geçici DB kaldırıldı, volume ve `portal_demo` korunmuştur.
- İzole E2E API (PID `17553`, port `8001`) kontrollü olarak tanılama worktree'sindeki `backend/app` koduyla yeniden başlatıldı. Çalışma dizini ve `.env.demo` izole `quiz-e2e-20261206` alanında kaldı; `.env.demo` içeriği gösterilmedi. Tanılama logu `.demo-logs/ai-quiz-diagnostic-api-20261206.log` dosyasına `0600` izinle yazılıyor. Uygulama gerçekten tanılama worktree'sindeki `practice.py` modülünü yükledi.
- E2E doğrulama: API ve DB health `200`, frontend `200`, Keycloak discovery `200` ve issuer eşleşmesi doğru. RAG araması yalnız SG-DEMO kursunda sentetik SQL Injection belgesinden 1 chunk buldu; kayıtlı embedding boyutu `1024`. Önceki başarısız terminal quiz satırı ve test verileri korundu. Gemini anahtarının varlığı yalnızca boolean olarak denetlendi; fallback kapalı. Bu turda Gemini isteği yapılmadı.
- Bir sonraki gerçek, 5 soruluk deneme için kullanıcıdan ayrıca açık onay bekleniyor. Commit/push/merge yapılmadı; korumalı demo ve geliştirme DB/Keycloak/volume'ları değiştirilmedi.

### Handoff — 2026-12-06 / Developer B — Quiz JSON biçimlendirme ve parser iyileştirmesi
- Önceki canlı denemede yalnızca `stage=json_parsing`, `category=invalid_json` saklandı; ham model cevabı tutulmadığı için geçmiş cevabın fenced JSON, ek metin, kesilme veya başka bir biçim olup olmadığı bilinmiyor. Canlı Gemini isteği bu çalışmada tekrarlanmadı.
- Kurulu LiteLLM `1.108.1` API'sinde `gemini/gemini-3.5-flash` için `supports_response_schema=True` ve `response_format` desteği statik olarak doğrulandı. Quiz'e özel JSON schema, `practice.py` çağrısından mevcut `llm.gateway.complete` üzerinden gönderiliyor. Gateway'in `response_format` parametresi isteğe bağlıdır; Tutor ve diğer mevcut çağrılar bu parametreyi vermediği için runtime istekleri değişmez. Gateway Completion'a güvenli `finish_reason` metadatası eklendi.
- Parser ham JSON'u ve yalnızca eksiksiz tek bir ```json``` fence içeriğini kabul eder; arada/sonunda prose, çoklu payload, kesik veya boş yanıtı onarmaz. Mevcut Pydantic strict schema, dört farklı seçenek, doğru seçenek üyeliği, exact requested question count ve retrieved course chunk/source-evidence doğrulamaları aynen zorunludur. JSON schema retrieved document/chunk kimliklerini de provider'a enum olarak verir; çift eşleşmesi ve quote doğrulaması backend'de tekrar kontrol edilir. Structured-output isteğinin boş provider yanıtı Quiz'e boş içerik olarak döner ve fallback/ikinci üretim başlatmaz. Güvenli parse tanılaması yalnız provider/model, finish reason, uzunluk, boşluk, JSON hata konumu/satır/sütun ve kategori kaydeder; içerik/prompt/kimlik/token/ham exception yazılmaz.
- Değişen dosyalar: `backend/app/llm/gateway.py`, `backend/app/quizzes/practice.py`, `backend/tests/test_llm_gateway.py`, `backend/tests/test_quiz_generation_diagnostics.py`, bu Developer B kaydı. Yeni API alanı, migration veya Tutor response değişikliği yok.
- Hedefli testler `66 passed`. Ayrı RAM tabanlı, volume bağlanmamış `codex-quiz-json-test-final3-20261206` PostgreSQL container'ında Alembic upgrade, `alembic check`, tek head (`d541d1a75f90`) başarılı; tam backend paketi son kod üzerinde `324 passed, 0 failed, 0 skipped` (14 mevcut LiteLLM/Pydantic TypedDict uyarısı). Bu geçici container test sonrasında doğrulanarak kaldırıldı; korumalı WSL demo DB/Keycloak/volume'ları değiştirilmedi. Gerçek Gemini testi yapılmadı.
- `codex/ai-quiz-validation-diagnostics` dalı `origin/main` `2197848e` tabanında kalır; tüm önceki tanılama değişiklikleri korundu. Commit/push/merge yapılmadı. Yeni davranışın gerçek Gemini tarafından kabulü ve tek kontrollü tekrar testi hâlâ ayrıca onay/uygulama gerektirir; strict Pydantic ve kurs-kaynak kontrolleri testte korunmuştur.

### Handoff — 2026-12-06 / Developer B — Quiz üretimi timeout sınırının ölçülmesi
- `codex/ai-quiz-validation-diagnostics` worktree'sinde Quiz'e özel `QUIZ_GENERATION_TIMEOUT_SECONDS` ayarı eklendi. Varsayılan boş bırakılırsa mevcut ortak `LLM_TIMEOUT_SECONDS` davranışı korunur; `.env.example` açıklaması ve `demo.env.example` adayı `90` saniyedir. Ayar, `LLM_TOTAL_TIMEOUT_SECONDS` bütçesini aşarsa yapılandırma reddedilir.
- Quiz generation çağrısı bu override'ı gateway'e iletir. Yalnız bu çağrıda LiteLLM `timeout` ve gateway `asyncio.timeout` aynı uygulanan limite (kalan toplam bütçeyle sınırlandırılmış) ayarlanır. Timeout/yanıt belirsizliği terminal kalır; otomatik retry ve fallback eklenmedi. Tutor çağrısı override vermez ve önceki 40 saniyelik varsayılanını korur.
- Gateway tanılama olayları çağrı başlangıç/bitiş zamanını, süreyi, provider/model kimliğini, kullanılan süre sınırını, yanıt alınıp alınmadığını, hata sınıfını ve timeout katmanını kaydeder; prompt, yanıt gövdesi, anahtar, token ve öğrenci içeriği kaydedilmez. Kod/test değişiklikleri önceki yapılandırılmış JSON tanılama değişiklikleriyle birlikte izole worktree'dedir; gerçek Gemini çağrısı yapılmadı ve çalışan WSL demo/API yeniden başlatılmadı.
- Doğrulama: hash'li backend lock ile yalnız bu çalışma için `/tmp/codex-ai-quiz-timeout-venv-20261206` ortamı oluşturuldu; izole, loopback-only ve tmpfs PostgreSQL container'ında tam backend paketi `329 passed, 0 failed, 0 skipped`. Alembic upgrade/check/heads başarılı; tek head `d541d1a75f90`. Ruff ve `git diff --check` temiz. 14 Pydantic/LiteLLM `ReadOnly` TypedDict uyarısı var. Geçici test container'ı ve venv temizlenmeli; mevcut geliştirme/korumalı demo kaynakları kullanılmadı.
- Değişiklikler commit/push/merge edilmedi. Açık risk: yeni 90 saniyelik limit yalnızca izole demo `.env.demo` içinde etkinleştirildikten ve sadece izole API yeniden başlatıldıktan sonra kullanılabilir; gerçek sağlayıcının 90 saniye içinde yanıt vereceği kanıtlanmış değildir. Yeni canlı deneme ayrıca onaylanmalıdır.

### Handoff — 2026-12-06 / Developer B — İzole AI Quiz E2E hazırlığı
- Güncel `origin/main` ve bu diagnostic branch'in tabanı `2197848e3a346eba02bce86713aabbd50f113ac0`; mevcut uncommitted diagnostic/timeout değişiklikleri korundu. Yalnız izole quiz E2E alanındaki git dışı `.env.demo` dosyasına `QUIZ_GENERATION_TIMEOUT_SECONDS=90` eklendi; izinler `600` kaldı.
- E2E API `127.0.0.1:8001` kontrollü yeniden başlatıldı; yalnız API süreci değişti. API `PYTHONPATH` diagnostic worktree backend'ini, `PORTAL_ENV_FILE` ise quiz E2E alanını kullanır. Açılış doğrulaması structured JSON kodunu, Quiz 90s / toplam 140s / Tutor 40s ayarlarını, boş fallback listesini ve test DB hedefini doğruladı. E2E API logu `.demo-logs/ai-quiz-timeout-api-20261206.log` altında `600` izinlidir; erişim logu kapalıdır.
- İzole Compose projesi `siber-demo-ataha-c11f0e3f`: PostgreSQL `127.0.0.1:55434` ve kendine ait `siber-demo-ataha-c11f0e3f_postgres_data` volume'u; Keycloak `127.0.0.1:8181`, realm discovery issuer `http://127.0.0.1:8181/realms/siber-portal`. Geliştirme DB/Keycloak (`5432`/`8080`) ve korunan demo DB (`55432`, ayrı volume) değiştirilmedi. Frontend `127.0.0.1:3000` ve E2E PostgreSQL/Keycloak yeniden başlatılmadı.
- API health, DB health, frontend ve test realm discovery `200`. Tarayıcı reload sonrasında öğrenci oturumu korunarak SG-DEMO Quiz ekranı açıldı; generation isteği gönderilmedi. Önceki sentetik belge read-only sorguda 1 course-scoped chunk ve 1024 boyutlu embedding ile bulundu; yerel Ollama bge-m3 sentetik probe'u HTTP 200 / 1024 boyut verdi. Gemini isteği yapılmadı.
- API, ayrı hash-lock kurulmuş `/tmp/codex-ai-quiz-e2e-venv-20261206` Python ortamı ile çalışıyor; API açık kaldığı sürece bu venv silinmemelidir. Commit/push/merge, migration, seed veya DB yazma işlemi yapılmadı. Tek kontrollü Gemini quiz isteği için ayrıca kullanıcı onayı gerekir.

### Handoff — 2026-12-06 / Developer B — Tek AI Quiz E2E üretim denemesi
- Kullanıcının tek istek onayıyla mevcut test öğrenci oturumundan SG-DEMO için kolay seviyede SQL Injection önleme pratiği üretildi. Ön çağrı doğrulaması 90s Quiz / 140s total / 40s Tutor, structured `response_format`, boş fallback listesi ve loopback E2E servislerini doğruladı. Gateway güvenli logunda bir `llm_call_started`, sıfır `llm_call_failed` görüldü; ikinci Gemini isteği, retry veya fallback yapılmadı.
- Üretim başarılı: 5 soru, her soruda 4 seçenek; quiz `practice/ready` olarak test DB'ye kaydedildi. Ön izleme ve attempt ekranında doğru cevap/açıklamalar submit öncesi gösterilmedi. Beş soru da sentetik `Synthetic SQL Injection Prevention` belgesinin aynı SG-DEMO kursundaki geçerli chunk/document referansına ve sayfa 1'e bağlandı. Submit sonrası backend sonucu `5/5` (`100%`) verdi; tamamlanan attempt `submitted` olarak DB'de doğrulandı.
- Geçmiş listesi quiz öğesini ve “Quizi aç” aksiyonunu gösteriyor; bu aksiyon yalnız quiz önizlemesine dönüyor ve tamamlanan attempt sonucunu tekrar açmıyor. Bu nedenle sonuç geçmişinden yeniden görüntüleme kriteri mevcut frontend'de doğrulanamadı/karşılanmıyor; Developer C incelemeli. Yeni quiz/attempt başlatılmadı.
- Yalnız sentetik materyal ve izole E2E DB kullanıldı; korunan demo, geliştirme DB/Keycloak, Docker volume'ları ve gerçek öğretmen belgeleri değişmedi. Kod, DB şeması, migration, commit, push veya merge yapılmadı. Ham model yanıtı, prompt, API anahtarı ve token saklanmadı ya da raporlanmadı.

### Handoff — 2026-12-06 / Developer B — AI Quiz attempt geçmişi ve güvenli gönderim kurtarma
- İzole `codex/quiz-history-submit-recovery` worktree'si güncel `origin/main` `377dfaea36832488725d003d53701f134ddc32e0` tabanındadır; PR #46'nın merge commit'i bu tabanda doğrulandı. Çalışma commit/push/merge edilmedi.
- Öğrencinin kendi practice quiz attempt geçmişini listeleyen bir endpoint mevcut olmadığından, `GET /api/v1/courses/{course_id}/practice-quizzes/{quiz_id}/attempts` eklendi. Endpoint yalnız doğrulanmış öğrenci kimliği, enrollment ve practice quiz sahibi için çalışır; cevapları veya answer key'i döndürmez. Sayfalama `limit/offset`, varsayılan 20; tamamlananlar en yeni önce, açık denemeler sonra gelir. Yeni migration gerekmedi; mevcut quiz/attempt tabloları kullanılır. Sözleşme `docs/contracts/quiz.md` içinde güncellendi.
- Quiz geçmişinden açarken en yeni tamamlanmış attempt varsayılan seçilir; önceki denemeler listelenip tekrar açılabilir. Tamamlanmamış attempt mevcut seçimleriyle sürdürülür; sonuç görünümü puan, doğru/yanlış sayısı, öğrencinin seçimi ve yalnız backend'in `answer_visibility` gereği gönderdiği doğru cevap/açıklamaları gösterir. Başka öğrencinin attempt'i backend'de mevcut 404 sahiplik kontrolüyle reddedilir.
- Belirsiz gönderim/network hatasında önce `GET /api/v1/quiz-attempts/{attempt_id}` ile durum okunur. Submitted ise kayıtlı sonuç gösterilir ve cevap PUT'u yinelenmez. Hâlâ açıksa kayıtlı seçimlerle karşılaştırılır; güvenli devam gerekiyorsa aynı `client_request_id` kullanılır. `409` sonrası yalnız durum okunur; açık attempt'e körlemesine yeniden yazma/gönderme yapılmaz. Belirsizlik sürerken cevap kontrolleri kilitlenir; yeni attempt veya yeni submission kimliği üretilmez.
- Değişen dosyalar: `backend/app/quizzes/router.py`, `backend/app/quizzes/schemas.py`, `backend/app/quizzes/service.py`, `backend/tests/test_quizzes.py`, `docs/contracts/quiz.md`, `frontend/components/practice-quiz.tsx`, `frontend/components/practice-quiz.test.tsx`, `frontend/lib/quizzes.ts`, `frontend/lib/quizzes.test.ts`, `handover.md`.
- Testler: güncel kilitli frontend bağımlılıkları kuruldu; tam frontend paketi `99 passed`; ESLint, `tsc --noEmit` ve Next.js production build başarılı. İzole geçici, yalnız loopback'te yayınlanan ve PostgreSQL verisi tmpfs'te tutulan test DB'sine mevcut Alembic head uygulandı; `backend/tests/test_quizzes.py` `19 passed`. Tam backend paketi bu turda çalıştırılmadı. `npm ci` raporunda kilitli bağımlılık ağacında 8 audit bulgusu (7 moderate, 1 critical) göründü; dependency/lockfile değiştirilmedi.
- Gerçek Gemini çağrısı, canlı/korunan WSL demo, mevcut attempt kayıtları, geliştirme DB/Keycloak ve kalıcı Docker volume'ları kullanılmadı/değiştirilmedi. Açık inceleme noktası: yeni student-owned attempt-list endpoint'inin API/contract review'ü; frontend PR öncesi CI de çalıştırılmalı.

### Handoff — 2026-12-06 / Developer B — Quiz history/recovery son PR doğrulaması
- Önceki kayıttan sonra izole PostgreSQL/pgvector üzerinde tam backend paketi çalıştırıldı: `328 passed, 0 failed, 1 skipped`. Tek skip `tests/test_demo_env.py:79` Windows test oturumunun symlink oluşturmasına izin verilmemesidir; test atlanarak gizlenmedi. 14 mevcut Pydantic/LiteLLM `ReadOnly` TypedDict uyarısı raporlandı.
- Test DB'si yalnız `127.0.0.1:55437` üzerinde, geçici tmpfs ve Docker volume mount'u olmadan çalıştı. Alembic `upgrade head`, `check` ve `heads` geçti; tek head `d541d1a75f90`. Container test sonunda durdurulup otomatik kaldırıldı; geliştirme ve korunan demo DB/volume'ları kullanılmadı.
- Tam frontend doğrulaması: `99 passed`; ESLint, `tsc --noEmit` ve production build başarılı. `git diff --check` ve diff secret-pattern taraması temiz. `npm ci` çıktısında lockfile bağımlılıkları için 8 audit bulgusu (7 moderate, 1 critical) vardı; bağımlılıklar değiştirilmedi, `npm audit fix` uygulanmadı.
- Yeni practice attempt-list endpoint'i `docs/contracts/quiz.md` içinde Developer C için method/path, owner/enrollment yetkisi, pagination ve redacted response alanlarıyla tanımlıdır. Yeni migration yoktur. Gerçek Gemini isteği yapılmadı; canlı WSL demo, geliştirme DB/Keycloak ve kalıcı Docker volume'ları değiştirilmedi.
- Değişiklikler `codex/quiz-history-submit-recovery` dalında PR için hazırlanıyor; merge yapılmadı.

### Handoff — 2026-12-06 / Developer B — M2.1 Student Progress backend
- Güncel `origin/main` `e28304978fb8fa1784909be7e7042340491ac112`; PR #47 merge commit'i bu HEAD'de doğrulandı. M2 için önceki worktree/branch yoktu. Çalışma `feature/student-progress-m2` izole worktree'sinde başlatıldı; temel branch temiz `origin/main` idi.
- `GET /api/v1/courses/{course_id}/progress/me` eklendi. Yalnız doğrulanmış JWT `sub` ile bulunan mevcut yerel öğrenci profili, `student` rolü ve mevcut ders kaydı kullanılır; `student_id` kabul edilmez. Erişilemeyen ders/profil 404, yanlış rol 403; hata gövdeleri `application/problem+json` biçimindedir.
- Quiz modülünün salt-okunur servis arayüzü mevcut `quizzes`, `quiz_questions`, `quiz_attempts` ve `quiz_attempt_answers` verilerinden yalnız `submitted` ve zamanı kayıtlı attempt'leri getirir. Practice ve teacher quiz sonuçları ayrı istatistiklerde tutulur. Cevap anahtarı, seçilen seçenek, açıklama veya öğrenci kimliği dışarı verilmez; doğruluk yalnız modül içinde toplulaştırılır.
- Yanıt metrikleri: tamamlanan attempt ve distinct quiz sayıları, kaydedilmiş cevap satırı sayısı, doğru/yanlış sayıları, konu ve zorluk grupları, kronolojik skor geçmişi, son 10 etkinlik ve aynı quiz'deki tekrarlı tamamlamalar. Konu/zorluk mevcut soru alanından, yoksa quiz alanından alınır; metadata yoksa kategori uydurulmaz. Mod bazlı ortalama `sum(score_points)/sum(max_points)` ağırlıklı hesaplanır; skor alanı olmayan attempt'ler completed sayılır ancak ortalamaya girmez ve `scored_attempts` ile payda görünür. Öğretmen onaylı ödev/not tabloları main'de bulunmadığından ödev metriği ve overall course grade üretilmez. AI/LLM çağrısı yoktur.
- `docs/contracts/progress.md` M2.1 yanıt şeması ve boş veri davranışıyla güncellendi; yeni hesaplama/pagination kararları **PROPOSED — NOT APPROVED** olarak işaretli kaldı. `docs/decisions.md` ve diğer geliştirici kayıtları değiştirilmedi. Migration gerekmedi; Alembic mevcut tek head `d541d1a75f90`.
- Değişiklikler: `backend/app/progress/{__init__.py,router.py,schemas.py,service.py}`, `backend/app/quizzes/service.py` (yalnız progress activity okuma servisi), `backend/app/api/router.py`, `backend/app/main.py` (progress problem+json route kapsamı), `backend/tests/test_quizzes.py`, `docs/contracts/progress.md`, bu handover kaydı.
- Doğrulama: izole, yalnız loopback `127.0.0.1:55439` üzerinde, tmpfs veri dizinli ve kalıcı Docker volume'u olmayan `progress_m2_test` pgvector DB'si kullanıldı. Odak progress testleri `4 passed`; tam backend `332 passed, 0 failed, 1 skipped` (tek skip `test_demo_env.py:79`, Windows ortamında symlink oluşturma izni yok). Alembic downgrade base → upgrade head, `alembic check` ve `heads` başarılı; tek head `d541d1a75f90`. Önceden var olan 14 Pydantic `ReadOnly` TypedDict uyarısı mevcut.
- Çalıştırılan Windows çalışma alanında Ruff kurulu olmadığından Ruff lint **NOT RUN**; bu uygulama hatası değildir. `pip check`, Python `compileall`, `git diff --check`, değişen dosya kapsamı kontrolü ve secret-pattern taraması başarılı; gizli bilgi bulunmadı. Test için oluşturulan `codex-progress-m2-pg` geçici container'ı ve geçici kimlik dosyaları kaldırıldı; kalıcı Docker volume'u kullanılmadı/silinmedi. Çalışan WSL demo, geliştirme DB/Keycloak ve kalıcı volume'lar kullanılmadı/değiştirilmedi. Gerçek Gemini isteği yok. Değişiklikler commit/push/merge edilmedi.
- A/C ile onay bekleyen: hesaplama kuralları ve history sıralama/son 10 sınırı, practice/official görünümü, erişim/retention yaklaşımı. Pagination M2.1 endpoint'inde yoktur; sınırsız geçmişin büyümesi için sonraki aşamada sayfalama kararı gerekebilir.

### Handoff — 2026-12-06 / Developer B — M2.1 progress PR son hazırlığı
- `feature/student-progress-m2` worktree'si korundu; `origin/main` halen `e28304978fb8fa1784909be7e7042340491ac112`, dal bu main'i içeriyor. Çalışma commit/push edilmedi.
- Analytics/security review'ünde submitted-only filtresi, her modda ayrı ağırlıklı ortalama (`sum(score_points)/sum(max_points)`), distinct quiz sayımı, metadata yokken kategori üretmeme, sadece gerçek answer satırları üzerinden konu/zorluk yüzdesi ve stabil timestamp sıralaması doğrulandı. Sıfır/null maksimum puan denominatörü ortalamadan dışlanıyor; average `null` oluyor. Practice sonuçları official quiz metriklerine karışmıyor. Mevcut testlere 5/5, 3/5, değişken 5/10 sorulu ağırlıklı ortalama, kısmi cevapsızlık ve invalid denominator assertion'ları eklendi.
- Score history yanıtı PROPOSED olarak sayfalandı: `limit=30`, `offset=0`, limit aralığı 1–100, offset 0–1,000,000. Varsayılan sayfa en yeni 30 attempt'i içeriyor, sayfa içi sıralama eskiden yeniye; offset daha eski kayıtlara gider. `total`, all-time aggregate, mode stats, topic/difficulty, repeated info ve son 10 `recent_activity` sayfalamadan etkilenmez. `docs/contracts/progress.md` kesin response ve no-data örneğiyle güncellendi; shared contract **PROPOSED — NOT APPROVED** olarak kaldı.
- İki progress testi daha eklendi (history pagination/aggregate sınırı ve invalid denominator). Progress odak testleri `6 passed`; tam backend `334 passed, 0 failed, 1 skipped` (yalnız Windows symlink izni `tests/test_demo_env.py:79`), 14 mevcut Pydantic `ReadOnly` TypedDict uyarısı. `pip check`, `compileall`, Alembic `check` ve tek head (`d541d1a75f90`) başarılı. Test DB yalnız loopback/ tmpfs, kalıcı volume'suzdu.
- Değişen alanlar yalnız M2 progress backend, quiz progress-read service, progress contract, progress regression tests ve Developer B handover kaydıdır. Migration yok; Quiz scoring, frontend, Tutor/RAG/voice/avatar değişmedi. Gerçek Gemini/öğretmen materyali kullanılmadı. Çalışan WSL demo, development DB/Keycloak ve kalıcı volume'lar korunmuştur. Ruff kurulu olmadığından Ruff **NOT RUN**; `git diff --check`, secret-pattern taraması ve 10 dosyalı scope kontrolü başarılıdır.

### Handoff — 2026-12-06 / Developer B — M2.2 Teacher Progress Analytics
- PR #48'in `7cfba02ec39d3a484b4bb6207c2e1eeef8761e38` merge commit'i güncel `origin/main` üzerinde doğrulandı. M2.2, bu main tabanındaki izole `feature/teacher-progress-m22` worktree'sinde hazırlandı; `feature/student-progress-m2` worktree'si değiştirilmedi.
- `GET /api/v1/courses/{course_id}/progress` ekleniyor. Doğrulanmış Keycloak `sub` ile local teacher profili çözülür; teacher rolü zorunludur ve ek olarak course-service strict owner check'i yapılır. Başka öğretmenin dersi 404 döner; öğrenciler 403; profile/course görünürlüğü olmayan istekler 404. Yalnız mevcut enrollment roster'ı ve `submitted` quiz attempt'leri kullanılır.
- M2.1 `_statistics` ve `_build_student_progress` hesaplamaları tekrar kullanılır. Practice ve official quiz'ler ayrı; sınıf ortalaması her öğrencinin kendi mode bazlı puan ağırlıklı ortalamasının eşit ağırlıklı ortalamasıdır, öğrenci sample sayısı döner. Topic oranlarında cevap örnek sayısı ve distinct öğrenci sample sayısı vardır. Practice/topic tekrarları sample count içinde kalır ve bireysel repeated-attempt listesiyle tanımlanır. Öğrenci skor geçmişi son 10 gönderilmiş attempt için kronolojik sıradadır. Answer key, selected option ve explanation dönmez. Ödev verisi veya LLM kullanılmaz.
- Öğrenci roster'ı `limit=20` (1–100), `offset=0` ile sayfalanır; tam-roster class/topic istatistikleri sayfadan bağımsızdır. `docs/contracts/progress.md` M2.2 endpoint/response ve empty behavior ile güncellendi; kararlar **PROPOSED — NOT APPROVED** kalır. Migration beklenmiyor; Quiz scoring/attempt davranışı değiştirilmedi.
- Doğrulama: `tests/test_quizzes.py -k "teacher_course_progress or student_progress or progress_average or progress_history"` → `9 passed, 19 deselected`; tam backend `337 passed, 0 failed, 1 skipped` (tek skip `tests/test_demo_env.py:79`, Windows symlink permission). Testler yalnız geçici `progress_m22_test` PostgreSQL/pgvector container'ında çalıştı; container loopback `127.0.0.1:55443`, tmpfs, Docker volume mount'suzdur. Alembic `upgrade head`, `check` ve `heads` doğrulandı; tek head `d541d1a75f90`. Hash'li `requirements.lock` ile ayrı Python 3.12 venv kuruldu; `pip check`, `git diff --check`, scope ve secret taramaları başarılıdır.
- Değişen dosyalar: `backend/app/courses/service.py` (strict course-owner read), `backend/app/progress/{router.py,schemas.py,service.py}`, `backend/app/quizzes/service.py` (course-roster submitted activity read), `backend/tests/test_quizzes.py`, `docs/contracts/progress.md`, bu Developer B kaydı. GitHub CI bu push öncesi çalışmadı; gerçek Keycloak ve frontend E2E doğrulanmadı. Sınıf aggregation'ı tüm roster/submitted activity verisini okur; çok büyük derslerde SQL-side aggregation/index optimizasyonu gerekebilir.
- Son diff yalnız bu 8 M2.2 dosyasını içerir; conflict marker yoktur ve `docs/architecture.pdf` değişmemiştir. Test container'ı yalnız loopback/tmpfs kullandı, kalıcı volume'u yoktu ve testten sonra kaldırıldı. Korunan WSL demo, development DB/Keycloak, mevcut Docker volume'ları, frontend, Tutor/RAG/voice/digital twin değiştirilmedi. Gerçek Gemini isteği yok.

### Handoff — 2026-12-06 / Developer B — M2.3 Progress Dashboard frontend
- PR #48 ve #49, güncel `origin/main` (`5b15417552c88d6beada5d75b7d8bc1e708af362`) üzerinde merge edilmiş olarak doğrulandı. M2.3, bu main tabanlı `feature/progress-dashboard-m23` izole worktree'sinde hazırlandı; mevcut M2 worktree'leri korunmuştur.
- Öğrenci `/ders/{courseId}/ilerleme` görünümü `GET /api/v1/courses/{course_id}/progress/me?limit=30&offset=...` kullanır; öğretmen `/hoca/{courseId}/ilerleme` görünümü `GET /api/v1/courses/{course_id}/progress?limit=20&offset=...` kullanır. Her iki istek de mevcut ortak API istemcisiyle Keycloak access token'ını Bearer olarak iletir; kullanıcı/ders yetkisi backend'de doğrulanır.
- Öğrenci dashboard'u tamamlanan/farklı quiz sayıları, doğru/yanlış toplamları, kronolojik puan grafiği, konu örnek sayıları, practice/official ortalamaları, tekrar bilgisi ve son etkinliği gösterir. Skor geçmişi backend limit/offset sayfalamasını izler; toplu metrikler etkilenmez.
- Öğretmen dashboard'u kayıtlı/tamamlayan öğrenci sayıları, backend'in öğrenci eşit ağırlıklı practice/official sınıf ortalamaları ve örnek sayıları, en düşük başarı oranlı en fazla beş konu ile sayfalı öğrenci özet tablosunu gösterir. Bu ekran ders notu veya mastery iddiası sunmaz. API yanıtında bulunmayan alan veya ödev metriği uydurulmamıştır; progress sözleşmesi **PROPOSED — NOT APPROVED** olarak bırakılmıştır.
- Dosyalar: `frontend/lib/progress.ts`, `frontend/lib/progress.test.ts`, `frontend/components/progress-dashboard.tsx`, `frontend/components/progress-dashboard.test.tsx`, `frontend/app/ders/[courseId]/layout.tsx`, `frontend/app/ders/[courseId]/ilerleme/page.tsx`, `frontend/app/hoca/[courseId]/layout.tsx`, `frontend/app/hoca/[courseId]/ilerleme/page.tsx`, bu handover kaydı. Backend, Tutor/RAG/voice/avatar, DB ve migration değişmedi.
- Doğrulama: WSL Node 22 ile `npm ci`; ESLint başarılı; `next typegen` ve `tsc --noEmit` başarılı; frontend paketi `109 passed` (8 test dosyası); Next.js production build başarılı. `npm ci` kilitli bağımlılıklar için 8 audit bulgusu (7 moderate, 1 critical) raporladı; dependency/lockfile değişmedi. `git diff --check`, diff-scope ve secret-pattern kontrolleri başarılı; GitHub CI henüz çalışmadı. Gerçek Keycloak tarayıcı testi yapılmadı.

## Developer B — M1/M2 Completion

### Handoff — 2026-12-06 / Developer B — M1/M2 tamamlanması ve M3 devri

**Birleşme doğrulaması:** Güncel `origin/main` `ac5cf0865fe58f184e924ac87be8094d63b423da` (PR #50 merge commit'i). PR #47 (`e28304978fb8fa1784909be7e7042340491ac112`), #48 (`7cfba02ec39d3a484b4bb6207c2e1eeef8761e38`), #49 (`5b15417552c88d6beada5d75b7d8bc1e708af362`) ve #50 (`ac5cf0865fe58f184e924ac87be8094d63b423da`) GitHub'da `MERGED` ve güncel ana dalın ataları olarak doğrulandı.

**M1 Quiz:** Öğretmen quiz'i ve öğrenciye özel AI practice quiz akışı main'de. M1.5, mevcut ders kapsamlı RAG/Gemini altyapısını kullanıyor; yapılandırılmış JSON doğrulaması ve Quiz'e özel 90 saniyelik timeout içeriyor. Üretilen quiz/attempt sonuçları kalıcıdır; quiz geçmişi ve belirsiz submission sonrası güvenli sonuç kurtarma PR #47 ile main'e alındı. İzole sentetik SQL Injection materyaliyle gerçek Gemini E2E'de 5 soru üretildi, kaynaklar doğrulandı, cevap anahtarı submission öncesi gizli kaldı; backend puanlaması 5/5 = 100/100 ve ayrı bir deneme 3/5 = 60/100 olarak doğrulandı. Bu test gerçek öğretmen materyali veya gerçek öğrenci notu kullanmadı.

**M2 Student/Teacher Progress:** Öğrenci `GET /api/v1/courses/{course_id}/progress/me`, sahibi öğretmen `GET /api/v1/courses/{course_id}/progress` uçları ve iki role ait dashboard'lar main'de. Practice ve official metrikler ayrıdır; öğrenci erişimi doğrulanmış kimlik ve ders kaydıyla, öğretmen erişimi ders sahipliğiyle sınırlandırılır. Hesaplamalar yalnız tamamlanmış attempt'leri kapsar; progress verisi quiz answer key'lerini içermez. Progress sözleşmesi `docs/contracts/progress.md` içinde **PROPOSED — NOT APPROVED** durumundadır; bu kayıt sözleşme kararlarını onaylamaz.

**İzole M2 browser E2E:** Test öğrencisi SG-DEMO ilerleme ekranında 2 tamamlanmış attempt, 1 farklı quiz, 100/100 ve 60/100 skorları, 8/10 doğru, %80 practice ortalaması ve %80 SQL Injection konu performansı gördü. Test öğretmeni ekranında 1 kayıtlı öğrenci ve quiz tamamlamış 1 öğrenci; %80 practice sınıf ortalaması, 2 attempt, 8 doğru/2 yanlış ve öğrenci tablosunda %100/%60 skorları görüldü. Öğrenci ve öğretmen API istekleri HTTP 200 döndü; UI değerleri API/izole DB kayıtlarıyla eşleşti. E2E sonucu **PASS**. Bunlar izole, sentetik test verileridir; gerçek öğrenci notu değildir. Boş veri, çok sayfalı pagination ve başka kursa yetkisiz tarayıcı erişimi bu manuel E2E turunda ayrıca denenmedi.

**Sınırlamalar ve güvenlik:** Çok büyük veri hacimlerinde sınıf aggregation sorguları SQL tarafında optimize edilebilir. Empty-data browser E2E, birden çok sayfalı pagination browser E2E ve cross-course unauthorized browser E2E ayrıca doğrulanmalıdır. Gerçek öğretmen materyalleri için izin ve ayrı veri/erişim doğrulaması gerekir. Korunan WSL demo, geliştirme DB/Keycloak ve mevcut Docker volume'ları değiştirilmemelidir; izole E2E DB/volume'ları da silinmemelidir. Secret'lar, yerel modeller ve DB dump'ları Git'e eklenmez.

**Bu handover PR'sinin kapsamı:** Yalnızca `handover.md`; uygulama/API, migration, test, servis, veritabanı veya sözleşme durumu değişikliği yoktur. Bu kayıt için yeni test çalıştırılmadı; doğrulama PR merge durumları, güncel main ve daha önce yürütülen izole browser/API E2E gözlemlerine dayanır.

### Handoff — 2026-12-12 / Developer B — #52 nihai not onayı

- `POST /api/v1/assignment-submissions/{id}/grade/approve` yalnızca ders sahibi öğretmene açık. Yalnız admin rolü 403 alır. Başka dersin admin ve öğretmen rolüne sahip kullanıcısı 404 alır.
- Değişen dosyalar: `backend/app/assignments/service.py`, `backend/tests/test_assignments.py`, `docs/contracts/assignments.md` ve bu kayıt. Yeni migration, bağımlılık veya API alanı yok. Sözleşme taslak statüsünde.
- Backend: 213 geçti, 136 atlandı. Admin-only regresyonu geçti. Sahiplik ve not görünürlüğü için PostgreSQL entegrasyon senaryosu izole DB bekliyor. Alembic tek head `0007_assignments`. PR CI bu yerel düzeltmeyi henüz içermiyor.

### Handoff — 2026-12-13 / Developer B — #53 sağlayıcı sınırı ve main entegrasyonu

- #38 ve #52 içeren `main` (`e38c8af`) normal merge ile alındı. Karar kaydında K22, K24 ve K25 korundu. #52'nin ders sahibi öğretmen onayı ve `0007_assignments` revizyonu değişmedi.
- Değişen B kapsamı: `.env.example`, `backend/app/core/config.py`, `backend/app/llm/gateway.py`, `backend/app/assignments/ai.py`, `backend/tests/test_assignment_ai.py`, ödev sözleşmesi, karar kaydı ve bu handover girdisi. Yeni API ucu, bağımlılık veya migration eklenmedi. Grading kapalı varsayılanlıdır; açıldığında operatörce onaylanan yerel Ollama modeli ve açık sağlayıcı ayarı gerekir. Eksik ayar 503 döner. Tutor modeli, anahtarı ve yedekleri kullanılmaz.
- İzole PostgreSQL/pgvector: 389 geçti, 2 atlandı (NumPy ve Windows symlink izni). `0007 → 0008 → 0007 → 0008`, tek head ve `alembic check` başarılı. Frontend: 178 test, lint ve build başarılı. Gerçek sağlayıcıya öğrenci metni gönderilmedi. Son PR CI ve dağıtımda onaylı yerel model seçimi bekliyor.

### Handoff — 2026-12-13 / Developer B — #42 dijital ikiz entegrasyonu

- #38, #52 ve #53 içeren `main` (`aced028`) normal merge ile alındı. API router, karar kaydı ve handover çatışmalarında bütün router kayıtları ve iki tarafın tarihsel girdileri korundu.
- Tutor ses/video çıkışı imzalı izni temsil eden kayıttaki `course_id` ve `teacher_user_id` ile sınırlandı. Öğrencinin kaydı ve güncel ders sahibi doğrulanıyor. Klon ses ve avatar aynı yetkili medya kimliğine sahip olmalı. Geri çekme sonraki isteği durduruyor. Voice/Twin config uçları isteğe bağlı `course_id` alıyor. Piper ve STT korunuyor. Kod kapsamı: kurs ve Tutor yetki servisleri, Voice/Twin, frontend medya istemcileri ve Tutor chat, ilgili testler ve medya belgeleri. Migration eklenmedi.
- İzole PostgreSQL/pgvector: 437 geçti, iki ortam bağımlı atlama (NumPy ve Windows symlink izni). NumPy/PyAV ile ayrı ses veri seti koşusu 10 geçti. Alembic tek head `0008_assignment_ai`, upgrade ve check başarılı. Frontend 197 test, lint, typecheck, build başarılı. Gerçek GPU ve yetkili medya ile canlı üretim bu koşunun kapsamı dışındaydı. Dağıtımda gerçek izin kaydı için ders ve öğretmen UUID alanları gerekli.

## NEXT OWNER — DEVELOPER A

### M3 — Assignments & Grading

Developer A, M3 ödev ve değerlendirme milestone'unun koordinasyonunu üstlenir:

- Öğretmen ödev oluşturma ve yayımlama.
- Öğrenci ödev gönderimleri.
- Öğretmen tanımlı rubric, manuel puanlama ve geri bildirim.
- Öğretmen onaylı nihai notlar.
- İsteğe bağlı AI puanlama önerileri yalnız ayrı ve onaylı sonraki kapsamda.

AI tarafından oluşturulan bir puan hiçbir koşulda öğretmen onayı olmadan nihai nota dönüşmemelidir. Başlamadan önce `docs/contracts/assignments.md`, `docs/contracts/progress.md`, `docs/decisions.md` ve mevcut auth/course, Quiz ve Progress modelleri incelenmelidir. API ve UI sözleşmeleri Developer C ile koordine edilmeli; **PROPOSED — NOT APPROVED** sözleşmeler ekip kararı olmadan `APPROVED` yapılmamalıdır. Bu devir, M3'ü uygulamaz ve tek başına yeni ürün/sözleşme kararlarını onaylamaz.


### Handoff — 2026-12-06 / Developer A — M3 ödevler ve hoca onaylı rubrik puanlama
- Branch: `feature/assignments-m3`, güncel `main` (`0b03f0f`) üzerinden. Kapsam (Developer A kararı): tam akış, AI puan önerisi yok.
- Backend (yeni `backend/app/assignments/`: `models.py`, `schemas.py`, `service.py`, `router.py`): hoca ödev oluşturur, taslağı düzenler, yayımlar; öğrenci metin teslim eder; hoca rubrikle taslak puan verir (`pending_approval`) ve onaylar (`approved`). Puan onaylanmadan öğrenciye görünmez, onaydan sonra değişmez. Hiçbir puan AI'dan gelmez.
- Migration: `0007_assignments` (`d541d1a75f90` üzerine): `assignments`, `assignment_submissions` tabloları. İzole PostgreSQL'de upgrade → downgrade → upgrade ve `alembic check` temiz, tek head.
- Uçlar (`/api/v1`): `POST/GET /courses/{cid}/assignments`, `GET/PATCH /courses/{cid}/assignments/{aid}`, `POST .../{aid}/publish`, `PUT/GET /assignments/{aid}/submissions/me`, `GET /courses/{cid}/assignments/{aid}/submissions`, `PUT /assignment-submissions/{sid}/grade`, `POST .../grade/approve`. Hatalar `application/problem+json`, `urn:portal:assignment:error:<code>`. Ayrıntı ve seçilen kurallar: `docs/contracts/assignments.md` §2a.
- Seçilen kurallar (öneri, ekip değiştirebilir; `docs/decisions.md` K24): metin ≤ 20.000 karakter; son tarihten sonra teslim yok; öğrenci puanlama başlayana kadar güncelleyebilir; yayımlanan ödev ve rubrik değişmez; puanlar tam sayı.
- Frontend: hoca `Ödevler` sekmesi (`/hoca/[id]/odevler`, ödev kontrol ekranı `/hoca/[id]/odevler/[aid]`), öğrenci `Ödevler` sekmesi (`/ders/[id]/odevler`). Yeni: `frontend/lib/assignments.ts`, `frontend/components/{teacher-assignments,assignment-grading,student-assignments}.tsx` ve testleri; iki layout'a birer sekme satırı.
- Paylaşılan dosyalar (B için işaretli, küçük): `backend/app/api/router.py` (router kaydı), `backend/app/main.py` (problem+json deseni ödev yollarını da kapsıyor; quiz/progress davranışı değişmedi), `backend/migrations/env.py` (model importu), `docs/contracts/assignments.md` (§2a eklendi, durum hâlâ PROPOSED). C'nin alanı: frontend ekranları ve iki layout sekmesi, C'nin onayı gerekli.
- Doğrulama: izole PostgreSQL'de tam backend `348 passed, 0 skipped` (yeni `tests/test_assignments.py` 10 test: taslak gizliliği, başka hoca 404, tekrar gönderim, kilit, son tarih, onaysız puanın gizliliği, onay sonrası donma, sayılar). Frontend: lint, `tsc`, `vitest` 149/149 (38 yeni), `npm run build` temiz.
- Denenmedi: gerçek Keycloak oturumuyla tarayıcıda uçtan uca akış; frontend testleri API'yi taklit eder.
- Bekleyen: A-B-C sözleşme onayı (kurallar ve alan şekilleri), C'nin ekran incelemesi, tarayıcı denemesi. Sonraki adım olarak ayrı PR: isteğe bağlı AI puan önerisi (A-B onayıyla) ve ilerleme panosuna ödev notları.

### Handoff — 2026-12-07 / Developer A — M3 isteğe bağlı AI rubrik önerisi
- Branch: `feature/assignment-ai-suggestion`, `feature/assignments-m3` (#52) üzerine; #52'ye bağlı.
- Backend: `backend/app/assignments/ai.py` (öneri isteme ve son öneri), `models.py`'ye `AssignmentAiSuggestion`, şemalar, iki uç: `POST/GET /api/v1/assignment-submissions/{sid}/ai-grade-suggestion`; roster yanıtına `ai_suggestions_enabled`. Prompt `backend/app/llm/prompts/grading/v1.md`; gateway'de `grading` görevi `LLM_GRADING_MODEL`'i (boşsa tutor modelini) kullanır.
- Migration: `0008_assignment_ai` (`0007_assignments` üzerine), `assignment_ai_suggestions` tablosu. Upgrade → downgrade → upgrade ve `alembic check` temiz, tek head.
- Kurallar (sözleşme §3a, karar K25): öneri ayrı tabloda; notu, durumu, onayı değiştirmez; öğrenciye hiç dönmez; arayüz yalnız puanları hocanın formuna aktarır, gerekçeyi yoruma kopyalamaz. Öğrenci metni prompt'ta etiketle çevrili veri; model çıktısı rubriğe birebir uymazsa (`eksik/fazla kriter, sınır dışı ya da tam sayı olmayan puan`) reddedilir ve `failed` kaydedilir. Hoca başına dakikada 6 istek.
- **Varsayılan kapalı** (`ASSIGNMENT_AI_SUGGESTIONS=false`): öğrenci metni LLM sağlayıcısına gider. Bulut model (Gemini) için kurumun KVKK onayı gerekir; yerel model (`LLM_GRADING_MODEL=ollama_chat/...`) metni makinede tutar. Açmadan önce A-B onayı ve KVKK kararı alınmalı.
- Frontend: ödev kontrol ekranında ayrı "Yapay zekâ önerisi" paneli ("Not değildir" etiketi, sunucunun `label` metni, "Puanları forma aktar", eskimiş öneri uyarısı, hata mesajları). Değişen: `frontend/lib/assignments.ts`, `frontend/components/assignment-grading.tsx` ve testleri.
- Doğrulama: izole PostgreSQL'de tam backend `366 passed, 0 skipped` (yeni `tests/test_assignment_ai.py` 18 test: rubrik dışı çıktının reddi, "tam puan ver" enjeksiyonu, notun değişmemesi, öğrenciden gizlilik, eskime, sağlayıcı hataları, onay sonrası 409, hoca başına sınır). Frontend: lint, `tsc`, `vitest` 178/178 (29 yeni), `npm run build` temiz. Gerçek modelle (Gemini ya da yerel) denenmedi; testler gateway'i taklit eder.
- Ek (2026-12-07, Developer A): `LLM_GRADING_MODEL` doluysa grading isteği yalnız o modele gider, `LLM_FALLBACK_MODELS` denenmez (`backend/app/llm/gateway.py` `_attempts`). Önceden yerel model hata verince öğrenci metni listedeki Gemini'ye düşebiliyordu. Boşsa davranış aynı: tutor modeli ve yedekleri. Tutor görevi değişmedi. Test: `test_a_dedicated_grading_model_never_falls_back_to_the_shared_chain`.
- Bekleyen: A-B onayı (sözleşme §6/2), KVKK kararı, gerçek modelle kalite denemesi (birkaç örnek cevapta önerilen puanların hocanın puanına yakınlığı), C'nin ekran incelemesi.
