# Windows GPU makinesi — kurulum günlüğü (avatar, aşama 3b)

Sahibi: Developer A · Branch: `feature/twin-avatar` (PR #42)

Bu dosya, avatarın çalışacağı Windows dizüstünde (RTX 4060) yapılan her adımı ve sonucunu sırayla
kaydeder. Diğer geliştiriciler GPU makinesinin hangi aşamada olduğunu, hangi ayarın seçildiğini ve
hangi sorunun çıktığını buradan görür. Kurulumun kendisi (komutlar) Developer A'nın
`WINDOWS-AVATAR-KURULUM.md` belgesindedir; bu dosya yalnız **ne yapıldığını ve ne çıktığını** yazar.

Gizlilik: portre, ses kayıtları, rıza dosyası, üretilen videolar, ders PDF'leri ve `.env` bu
dosyada yalnız adlarıyla anılır; içerikleri Git'e girmez (`twin-data/`, `voice-data/`,
`backend/models/` ve `.env` `.gitignore`'da).

## Durum özeti

| Adım | Konu | Durum |
| --- | --- | --- |
| 2 | Programlar (Python 3.12, uv, FFmpeg, Docker, Ollama, WSL 2) | Tamam |
| 3 | Repo, `feature/twin-avatar` | Tamam |
| 4 | Özel dosyalar yerine kondu | Tamam |
| 5 | SadTalker + CUDA torch + modeller | Tamam — `True RTX 4060` |
| 6 | Rıza dosyası (`twin_video`) | Tamam (form arşiv no'su bekleniyor) |
| 7 | Docker (Postgres, Keycloak) + Ollama modelleri | Tamam (Gemini anahtarı bekleniyor) |
| 8 | Backend venv + `[voice]` + alembic + pytest | Tamam — 215 geçti, 98 atlandı; Windows hatası bulundu |
| 9 | SadTalker tek başına ölçüm | Tamam — seçilen ayar: crop, enhancer yok |
| 10 | `TWIN_*` ayarları, backend | Tamam — `twin_disabled` yok |
| 11 | Demo kullanıcıları, ders, kaynak PDF | Tamam (11 ders PDF dosyası) |
| 12 | Frontend | Tamam — 95/95 test |
| 13 | Uçtan uca "Videolu dinle" + rıza geri çekme | Video geldi; geri çekme tamam; ses inceleniyor |

## Makine

| Özellik | Değer |
| --- | --- |
| İşletim sistemi | Windows 11 Pro |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU, 8188 MiB |
| NVIDIA sürücüsü | 621.40 (CUDA 11.8 şartını karşılıyor) |

## Günlük

### 2026-12-06

**Başlangıç durumu.** Git, Node.js, NVIDIA sürücüsü ve Claude Code kuruluydu. Python 3.12
(`py` başlatıcısı dahil), uv, FFmpeg, Docker Desktop ve Ollama yoktu. Repo ve SadTalker yoktu.

**Adım 2 — programlar.** `winget` ile kuruldu:

| Program | Sürüm | Sonuç |
| --- | --- | --- |
| Python | 3.12.10 | Kuruldu |
| uv | 0.13.13 | Kuruldu |
| FFmpeg (Gyan) | 9.1 | Kuruldu |
| Ollama | 0.40.21 | Kuruldu |
| Docker Desktop | 29.10.1 (Desktop 4.101.0) | Kuruldu |
| WSL 2 | `wsl --install --no-distribution` | Kuruldu; yeniden başlatma gerekli |

**Adım 3 — repo.** `C:\proje\siber-guvenlik-portali` klonlandı, `feature/twin-avatar`'a geçildi.
En üst commit `a61cc4d feat(twin): the professor's talking avatar ...`, çalışma ağacı temiz.

**Adım 4 — özel dosyalar.** Dosyalar USB yerine Developer A'nın doğrudan bu makineye verdiği
kopyalardan alındı.

- Portre → `twin-data/portre.jpg`. **192×262 px**: çok küçük; videonun bulanık çıkmasının asıl
  nedeni olacak. Hoca'dan yüzü tam karşıdan, en az ~512 px bir fotoğraf istenmeli.
- Hoca'nın bir ses kaydı (WhatsApp sesli mesajı, ~250 KB) → `voice-data/kayitlar/`. Avatar için
  gerekmez (avatar sesi Piper'ın genel Türkçe sesiyle üretir); ses klonu için tek kayıt yetmez,
  `docs/voice-clone.md` hedefi ~30 dakikadır. Şimdilik yalnız saklanıyor.
- 11 ders PDF'i (`CS_26_27_0` … `CS_26_27_10_Software_Security`) repo **dışında** duruyor;
  11.4. adımda `scripts/ingest_pdf.py` ile oradan yüklenecek.
- `git status --ignored`: `twin-data/` ve `voice-data/` yok sayılıyor; Git'e girmiyor.
- Piper Türkçe modeli henüz yok; 8. adımda `piper.download_voices` ile indirilecek.

**Adım 5 — SadTalker.** `C:\twin\SadTalker` (repo dışında), Python 3.10 ortamı `uv` ile.

- torch 2.0.1 / torchvision 0.15.2 / torchaudio 2.0.2 (cu118) ve belgede sabitlenen bağımlılıklar
  kuruldu.
- `torch.cuda.is_available()` → `True NVIDIA GeForce RTX 4060 Laptop GPU`.
- `basicsr` `functional_tensor` hatası **çıkmadı**: torchvision 0.15'te modül hâlâ var, yalnız
  kullanımdan kalkma uyarısı veriyor. Yama gerekmedi. (torchvision ≥ 0.17'ye geçilirse gerekir.)
- Model dosyaları (7 adet, ~1,7 GB) indi, hiçbiri 0 bayt değil:
  `mapping_00109`, `mapping_00229`, `SadTalker_V0.0.2_256.safetensors`, `alignment_WFLW_4HG`,
  `detection_Resnet50_Final`, `parsing_parsenet`, `GFPGANv1.4`.

**Adım 6 — rıza dosyası.** `twin-data/riza.json` oluşturuldu (Git dışında); kapsamlar
`tutor_answers`, `twin_video`; `expires_on` 2027-06-30. Developer A, projenin Hoca'ya teslim
edileceğini ve rızada sorun olmadığını bildirdi. Kayıttaki `document_ref` imzalı formun arşiv
numarası değil, bu beyanı gösteriyor; numara gelince güncellenecek.

Yeniden başlatma yapıldı, WSL 2 ve Docker Desktop çalışıyor (motor 29.10.1, WSL belleği ~7,4 GB).

**Adım 7 — altyapı.**

- `.env`, `.env.example`'dan üretildi (Git dışında). Keycloak yönetici, Keycloak DB ve demo
  kullanıcı parolaları rastgele, yalnız bu makineye özgü. `TUTOR_PROVIDER_MODE=rag`, ses
  (`faster-whisper` + `piper`) ve `TWIN_*` ayarları (adım 10) şimdiden yazıldı.
  `LLM_API_KEY` Developer A tarafından elle girilecek.
- `docker compose up -d`: `siber-portal-db` (pgvector 0.8.7, pg16) sağlıklı; Keycloak 26.3.3
  çalışıyor, `siber-portal` realm'i yanıt veriyor. İlk açılışta imaj indirme Ollama indirmesiyle
  çakıştığı için ~10 dk sürdü.
- Ollama: `bge-m3` (1,2 GB) ve `gemma3:4b` (3,4 GB) indi.
- Not: `gemma3:4b` yalnız Gemini'ye ulaşılamazsa yedek olarak çalışır; o sırada SadTalker da
  çalışırsa ikisi 8 GB VRAM'i paylaşır. Adım 13'te izlenecek.

**Adım 8 — backend.** Python 3.12 venv, `requirements.lock` (hash'li), `.[voice]`;
`alembic upgrade head` 0001 → 0005 hatasız; Piper `tr_TR-dfki-medium` indi (63 MB).

`pytest` ilk çalıştırmada: **213 geçti, 2 düştü, 98 atlandı** (toplam 313, Mac ile aynı).
Atlananlar `COURSE_TEST_DATABASE_URL` (yalıtılmış test veritabanı) istiyor.

Düşen iki test `tests/test_demo_env.py`'de; ikisi de Windows'a özgü:

1. `test_backend_reads_the_demo_file_...` — test `/repo/.env.demo` ve `/backend` metinlerini
   bekliyor, Windows `\` yazıyor. Yalnız test hatası.
2. `test_portal_env_file_replaces_the_developers_env` — alt süreç `SYSTEMROOT` olmadan
   başlatılınca Python `WinError 10106` ile açılmıyor. Bu **gerçek bir hata**: `scripts/demo_env.py`
   `OS_ESSENTIALS` yalnız Unix değişkenlerini aktarıyor, yani sınıf demosu Windows'ta backend'i
   ve npm'i başlatamaz.

Düzeltme (Developer A alanı, #32/#35 demo kodu): `OS_ESSENTIALS`'a Windows'un zorunlu, sır
içermeyen değişkenleri (`SYSTEMROOT`, `WINDIR`, `COMSPEC`, `PATHEXT`, `TEMP`, `TMP`,
`USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `PROGRAMDATA`, `PROGRAMFILES`) eklendi; testler yoldan
ve işletim sisteminden bağımsız yapıldı. Sonra: **215 geçti, 0 düştü, 98 atlandı.**
Kod değişikliği Developer A'nın onayıyla ayrı commit olarak gelecek.

**Adım 9 — SadTalker tek başına.** Ayrıntılı tablo `docs/twin-avatar.md` §4'te.

- Kısa metin (126 karakter, 7,5 sn ses): crop + gfpgan 110 sn, crop enhancer'sız 56 sn,
  full + gfpgan 133 sn, full enhancer'sız 55 sn. VRAM tepesi ~3,1 GB.
- Uzun metin (611 karakter, 37,7 sn ses): crop enhancer'sız **192 sn**, crop + gfpgan **489 sn**.
- **Bulgu:** `.env.example` varsayılanı (`full` + `gfpgan`, `TWIN_MAX_CHARS=600`,
  `TWIN_RENDER_TIMEOUT_SECONDS=300`) RTX 4060'ta uzun cevapta zaman aşımına düşer.
- Kalite (videolardan alınan karelere göre): `full` modda yüz küçük kalıyor, çünkü portre boy
  portresi; `crop` yüzü kareye dolduruyor. gfpgan belirgin biçimde daha net. Dudak senkronu
  Developer A'nın videoyu izlemesiyle değerlendirilecek.
- `basicsr`/`functional_tensor` hatası yok. Betikteki `Start-Process` çıkış kodu boş döndü
  (PowerShell kusuru); videolar ve `ffprobe` çıktıları çalıştırmaların başarılı olduğunu gösteriyor.

**Adım 9 kararı.** Developer A, `crop` + enhancer'sız ayarı seçti: `.env`'de
`TWIN_SADTALKER_PREPROCESS=crop`, `TWIN_SADTALKER_ENHANCER=` (boş = kapalı);
`TWIN_MAX_CHARS=600`, `TWIN_RENDER_TIMEOUT_SECONDS=300` korundu. En uzun cevapta ~3 dk.
Daha büyük portre gelince gfpgan yeniden değerlendirilebilir.

**Windows demo düzeltmesi** `a35bfcd` olarak push edildi (adım 8'deki bulgu).

**Adım 10 — backend.** `uvicorn app.main:app --host 127.0.0.1 --port 8000` (`--reload` yok).
Açılış logunda `twin_disabled` yok: rıza, portre ve SadTalker yolları kabul edildi.

**Adım 11 — demo verisi.**

- `sh infra/keycloak/seed-demo-users.sh` Git Bash'te iki nedenle çalışmadı: (1) `.env`'deki
  `APP_NAME` boşluk içeriyor ve tırnaksız, `set -a; . ./.env` onu komut sanıyor (Mac'te de aynı;
  yalnız uyarı); (2) betik `python3` çağırıyor, Windows'ta bu Microsoft Store kısayoluna gidiyor.
  Çözüm: `seed_demo_users.py` backend venv'iyle, `.env` `python-dotenv` ile yüklenerek çalıştırıldı.
  `test_student` ve `test_teacher` oluşturuldu. Kurulum belgesinin 11.1. adımı Windows için
  güncellenmeli.
- Keycloak kullanıcı kimlikleri admin API'sinden alındı; `seed_demo_course.py` dersi
  (`SG-DEMO 2026-guz`) oluşturdu ve öğrenciyi kaydetti.
- 11 ders PDF'i `ingest_pdf.py` ile derse yüklendi (yerel `bge-m3`). Slayt PDF'lerinden az metin
  çıkıyor (ör. 23 sayfadan 5 parça; bazı sayfalarda metin yok). Bazı sorularda "bulamadım"
  cevabı gelebilir; adım 13'te izlenecek.

**Adım 12 — frontend.** `npm ci`, `npm test` → **95/95**; `npm run dev` → http://localhost:3000.

**Adım 13 — uçtan uca.**

- İlk deneme: "Cevap çok uzun sürdü". Neden: `LLM_API_KEY` girilmemişti → Gemini
  `AuthenticationError` → yerel `gemma3:4b` 40 sn'ye yetişmedi → 504.
- Anahtar girildikten sonra yine zaman aşımı: `gemini-3.5-flash` doğrudan çağrıda da 60 sn'de
  yanıt vermedi, `gemini-3.5-flash-lite` 1,2 sn'de yanıt verdi. Portal zaman aşımında yedeğe
  bilerek geçmiyor. `.env`'de ana model `flash-lite`, `flash` yedekte. Sonra cevap ve video geldi.
- Ses: Developer A videoda ses duymadı. Backend'in kendi zinciri (PiperTTS → SadTalkerEngine)
  doğrudan çalıştırıldı: MP4 H.264 + AAC 16 kHz, ortalama -16 dB, yani ses var; `<video>`
  `muted` değil. Windows/tarayıcı ses ayarı kontrol ediliyor.
- Rıza geri çekme: `withdrawn_on` yazılınca yeniden başlatmadan `TwinUnavailable`
  (0,01 sn, SadTalker başlamadı); geri alınınca rıza yine geçerli. `riza.json` bire bir geri
  yüklendi.

**İyileştirmeler.**

- Portre: `images.jpg` (385×519, aynı fotoğrafın büyüğü) → GFPGAN ile bir kez 2x netleştirildi
  (`twin-data/portre-gfpgan-2x.jpg`). Video süresi değişmedi (55 sn), görüntü belirgin biçimde
  net. Eski portreler `twin-data/` içinde yedekte.
- `--batch_size` 8: 69 sn, 16: 128 sn (VRAM 7,3-7,9 GB'a çıkıp yavaşlıyor); varsayılan 2 en iyisi.
- Süre dağılımı: Face Renderer ~30 sn, kalan ~30 sn her videoda model yükleme. Kalıcı SadTalker
  süreci önerildi, yapılmadı.
- `localhost` bağlantısı bu makinede 2 sn sürüyor (IPv6 denemesi). `DATABASE_URL` ve
  `EMBEDDING_API_BASE` `127.0.0.1` yapıldı. `OIDC_ISSUER_URL` tarayıcının aldığı token'daki
  adresle aynı kalmak zorunda olduğu için değiştirilmedi.

**Tam test.** İzole `portal_test` veritabanı (alembic 0001 → 0005) ile
`COURSE_TEST_DATABASE_URL=...@127.0.0.1:5432/portal_test`: **313 passed, 0 skipped, 38 sn.**

**Ekibin güncellemesi alındı (2026-12-06 akşam).** `feature/twin-avatar`'a gelen 25 commit
(voice-clone-ready + güncel `main`: quiz #43-#45, 👍/👎 geri bildirimi, `fix(twin)` RTX 4060
varsayılanları) üzerine yerel commit rebase edildi; `handover.md` çakışmasında iki ek de korundu.
Demo ve test veritabanlarına `0006_message_feedback` ve iki quiz göçü uygulandı.
Yeni kodla: backend **362 passed** (izole test DB ile, atlanan yok), frontend **111/111**.

**Sunum hazırlığı.**

- `TWIN_MAX_CHARS=300` (ekibin varsayılanı; ~19 sn ses). 285 karakterlik örnek cevap portalın
  zinciriyle (PiperTTS → SadTalker, netleştirilmiş portre, crop, enhancer yok) 129 sn'de üretildi
  (Piper'ın ilk yüklenmesi dahil); video 18,2 sn, H.264 + AAC, ortalama -17,4 dB.
- Bu video sunumda canlı üretim uzarsa gösterilmek üzere makinede saklanıyor (Git dışında).
- Tek komutla başlatma betiği makinede (`C:\twin\portali-baslat.ps1`, Git dışında): Docker'ı
  gerekirse açar, Keycloak'ı bekler, Ollama'yı, backend'i (8000) ve frontend'i (3000) ayrı
  pencerelerde başlatır, ikisi de hazır olunca tarayıcıyı açar.
- `scripts/check_llm.py`: anahtar ayarlı; `flash-lite` ve `gemma3:4b` çalışıyor,
  `gemini-3.5-flash` hâlâ ulaşılamıyor (akşam 20:30). Ana model `flash-lite` olarak kalıyor.

**2026-12-06 gece — Developer A kısmının tamamlanması.**

- **RAG gerçek ders PDF'leriyle doğrulandı:** her dersten bir Türkçe soruda beklenen ders tutor'a
  giden ilk 6 parçanın içinde 11/11 (en kötü 3. sırada), hepsi eşik üstünde. Gerçek cevaplar
  1-4 sn, kaynaklı; ders dışı soruya "Ders kaynaklarında bu konuda bilgi bulamadım." Kaynak
  başlıkları demo veritabanında konu adlarıyla güncellendi (ör. "Ders 8 - Steganografi").
- **Avatar hızlandırıldı (`fb60ec8`):** `TWIN_SADTALKER_WORKER=true` ile SadTalker yüklü kalıyor;
  7,5 sn ses için 55-62 sn → 34 sn. Bu makinede açık. Isınma backend açılışında ~18 sn, GPU'da
  ~1,6 GB. Windows'ta denenenler: zaman aşımında süreç ağacının tamamı öldürülüyor (venv
  `python.exe` aracı süreç), sonraki istek yeni süreçle çalışıyor, `close()` ve zorla kapatılan
  backend sonrası sahipsiz süreç kalmıyor. Backend 369 passed.
- `.env`: `TWIN_MAX_CHARS=300` (ekip varsayılanı), `TWIN_SADTALKER_WORKER=true`.

**2026-12-06 gece — Hoca'nın sesi (XTTS-v2).** Developer A, avatarın Piper'ın genel sesiyle
değil Hoca'nın sesiyle konuşmasını istedi; motor olarak XTTS-v2 (yerel) seçildi.

- `C:\twin\xtts` (Python 3.11, torch 2.5.1 cu121, coqui-tts 0.25.3). Kurulumda `spacy`'nin
  istediği `click` eksik kaldı, ayrıca kuruldu. Model ~1,8 GB, `%LOCALAPPDATA%\tts` altında.
- Referans: `voice-data/kayitlar/hoca-ornek-01.ogg` (98 sn) → mono 22 kHz, sessizlik kırpılmış,
  ses seviyesi dengelenmiş `voice-data/referans/hoca.wav` (96 sn). Whisper: tek konuşmacı,
  akıcı Türkçe.
- Deneme: 8,9 sn ses 4,2 sn'de (yüklü modelle). Whisper ile anlaşılırlık iyi; bir teknik
  terim yanlış duyuldu.
- `.env`: `VOICE_TTS_PROVIDER=clone`, `VOICE_CLONE_ENGINE=xtts`, `VOICE_XTTS_*`. Backend
  açılışta iki işçiyi de (XTTS, SadTalker) başlatıyor; boşta GPU 3,85 GB.
- Yedek sunum videosu Hoca'nın sesiyle yeniden üretildi (Git dışında).
