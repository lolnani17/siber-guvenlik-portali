# Siber Güvenlik Öğrenme Portalı — Ortak Handoff

> **Durum tarihi:** 4 Kasım 2026  
> **Repo:** `lolnanil7/siber-guvenlik-portali`  
> **Ana dal:** `main`  
> **Son doğrulanan birleşim:** PR #5 — `feature/ai-tutor-backend`, merge commit `9120e3c`  
> **Belgenin amacı:** Developer A (RAG/AI), B (backend/entegrasyon) ve C (frontend) ile bunların Codex oturumları arasında güncel durum ve arayüz sözleşmelerini ortaklaştırmak.

**ÖNEMLİ:** Bu belge 4 Kasım 2026'ya kadar paylaşılan geliştirici raporları ve GitHub ekran görüntülerinden derlenmiştir. **Kod ve `docs/contracts/tutor.md` gerçek teknik doğruluk kaynağıdır.** Yeni bir işe başlamadan önce `main`'i çekin ve mevcut kodu kontrol edin. Codex oturumlarının birbirleriyle kendiliğinden iletişim kurduğu varsayılmamalıdır; iletişim GitHub PR'leri, yorumları, bu belge ve ekip görüşmeleri üzerinden yürür.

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

**Sık çakışan dosyalar:** `backend/app/api/router.py`, `backend/app/core/config.py`, `backend/app/main.py`, `backend/pyproject.toml`, `.env.example`, `README.md`, `docs/contracts/tutor.md`, migration dizini. Bu dosyaları değiştirmeden önce PR/ekip üzerinden koordine edin. `handoff.md` dosyasını herkes aynı anda düzenlemesin.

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
