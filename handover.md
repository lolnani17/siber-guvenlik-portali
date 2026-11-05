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

### Son handoff — 2026-11-05 / Developer C
- Branch ve PR: `feature/frontend-ui` (`origin/feature/web-tutor` üzerinden açıldı); PR hedefi `feature/web-tutor`. Henüz commit/push yok.
- Son merge commit (varsa): yok.
- Tamamlanan iş: Penpot tasarımına göre frontend ekranları (öğrenci: Derslerin, ders ana sayfası, AI Tutor, Hocayla ders, Quiz/sonuç, Gelişimim; hoca: Derslerim, Ders özeti, Öğrenciler). Tutor sohbet mantığı (polling, retry, `is_mock` etiketi, kaynak numaraları) `components/tutor-chat.tsx`'e taşındı; rol bazlı yönlendirme ve ortak `SessionProvider` eklendi. Ekran/API tablosu `frontend/README.md`'de.
- Değişen modüller: yalnızca `frontend/` (app, components, lib, lib/mocks, vitest config, package.json). Backend dosyalarına dokunulmadı.
- API/provider sözleşmesi değişti mi?: Hayır. Mevcut `/me`, `/courses/*`, `/enrollments`, `/tutor/*` uç noktaları kullanılıyor.
- Migration ve .env.example değişikliği?: Yok. Yeni npm bağımlılıkları: `@fontsource-variable/newsreader`, `@fontsource-variable/hanken-grotesk` (CSP `font-src 'self'` ile uyumlu gömülü font), `vitest` (dev, birim testleri).
- Çalıştırılan testler ve sonuçları: `npm test` 22/22 geçti; `npm run lint` temiz; `npx tsc --noEmit` hatasız; `npm run build` başarılı.
- Manuel smoke test: Yalnızca giriş sayfası headless Chrome ile görüldü. Keycloak + backend yerelde açık olmadığı için giriş sonrası ekranlar gerçek API ile denenmedi; ilk ortak smoke testte doğrulanmalı.
- Mock kalan işlevler: Ders ana sayfası, Quiz ve sonuç, Gelişimim, hoca Ders özeti. Veri yalnızca `frontend/lib/mocks/demo.ts`'de; ekranlarda "Örnek veri" uyarısı var, API hatasında mock'a düşülmüyor. Hocayla ders ekranında avatar yalnızca yer tutucu; gerçek ses/görüntü hocanın yazılı izni olmadan eklenmeyecek.
- Bilinen risk/hata: Öğrenci kaydı yalnızca portal kullanıcı UUID'si ile yapılabiliyor (öğrenci kendi ID'sini boş ders ekranında görür). KVKK rıza ekranı backend alanı olmadığı için yok.
- Sıradaki kişinin tam görevi: B için istekler: (1) cevap geri bildirim uç noktası, (2) atıfta `excerpt` alanı, (3) `/me` içinde KVKK rıza alanı + `/me/consent`, (4) kayıt için öğrenci arama uç noktası, (5) kalan soru hakkı bilgisi. Dokümanlardaki repo sahibi adı `lolnani17` olarak düzeltilmeli. Dijital ikizin ilk teslimde mi yoksa "Öncelik 2" mi olduğu ekipçe netleşmeli.
- İhtiyaç duyulan onay veya dosya: PR incelemesi (Selim); ortak smoke test için çalışan Keycloak + backend.

#### Developer B ve agent'ı için not (C frontend'inden çıkan backend işleri)
Frontend bu PR'de yalnızca şu uç noktaları kullanıyor: `GET /api/v1/me`, `GET /courses/enrolled`, `GET /courses/managed`, `GET /courses/{id}` (öğrenci ve hoca ders sayfası başlığı için), `POST /courses`, `GET/POST/DELETE /courses/{id}/enrollments`, `/tutor/conversations*`. Lütfen `frontend/` altına bak (`lib/api.ts`, `lib/courses.ts`, `lib/tutor.ts`, `frontend/README.md` ekran tablosu) ve aşağıdakileri değerlendir. Sözleşme değiştiren her madde AGENTS.md ve §9 gereği önce A-B-C onayı, `docs/contracts/` güncellemesi ve versiyonlama ister; onay yoksa yapma, PR yorumu olarak sor.

Eklenmesi beklenenler (öncelik sırasıyla):
1. **KVKK + araştırma rızası:** `/me` yanıtına rıza durumu alanları ve rızayı kaydeden bir uç nokta (ör. `PUT /api/v1/me/consent`). Frontend S02 Rıza ekranı tasarımda hazır, uç nokta gelince bağlanacak.
2. **Kayıt için öğrenci arama:** Hoca şu an öğrenciyi yalnızca portal UUID'siyle ekleyebiliyor. Hoca/admin'e kapsamlı, en az alan döndüren (id, display_name), sayfalı ve kötüye kullanıma karşı sınırlı bir arama uç noktası. Öğrenci e-postası/tam profil döndürülmemeli.
3. **Tutor cevabına geri bildirim:** ör. `POST /tutor/conversations/{id}/messages/{message_id}/feedback` (`helpful: bool`, isteğe bağlı kısa not). Yalnızca mesajın sahibi öğrenci.
4. **Atıflarda `excerpt`:** `SourceReference`'a kısa alıntı metni (telif §12.4 gereği kısa). Bu A'nın provider çıktısını da etkiler → A ile birlikte.
5. **Kalan soru hakkı:** kotanın kalan miktarını ve sıfırlanma zamanını döndüren alan veya uç nokta; frontend şu an yalnızca genel bilgi satırı gösteriyor.
6. Sonraki aşama (ilk demo için blocker değil): quiz, öğrenci gelişimi ve hoca sınıf özeti verisi. Şu an `frontend/lib/mocks/demo.ts`'deki örnek veriyle çalışıyor; şekli bu dosyadaki tiplerden görülebilir.

Kontrol edilmesi / çıkarılabilecekler (sadece değerlendirme, onaysız silme):
- `GET /api/v1/auth/me` ve `GET /api/v1/auth/teacher-only` frontend tarafından kullanılmıyor (frontend `GET /api/v1/me` kullanıyor). Smoke testler veya başka araçlar kullanmıyorsa kaldırılabilir ya da yalnızca geliştirme ortamına alınabilir.
- Tarayıcı `/api`'yi Next.js üzerinden aynı kökenden çağırdığı için CORS gerekmiyor; `CORS_ALLOWED_ORIGINS` doğrudan API erişimi için kalabilir, değiştirmek gerekmez.
- `docs/` ve `handover.md`'de repo sahibi adı `lolnanil7` yazıyor; doğrusu `lolnani17`.
