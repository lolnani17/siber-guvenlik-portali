# Karar kaydı

Kısa tutulur: her karar için ne, neden, nasıl geri alınır. Mimari kararlar (D1–D10) `architecture.pdf` içindedir; burası ilk sürümün uygulama kararlarıdır.

## İlk sürüm kapsamı (4 Kas 2026)

**Var:** öğrenci giriş yapar, kayıtlı olduğu dersin sohbetinde soru sorar veya konu anlattırır; tutor ders kaynağına dayalı, kaynak ve sayfa gösteren Türkçe cevap verir; kaynakta yoksa "Ders kaynaklarında bu konuda bilgi bulamadım." der. Kaynaklar komut satırından yüklenir.

**Yok (sonra):** quiz, ödev, hocanın sesi/videosu/üslubu, hocanın kendi PDF yükleme ekranı, internete açık sunucu.

**Demo:** sınıfta ekibin kendi makinesinde, hosting yok.

## Kararlar

| # | Karar | Neden | Geri dönüş |
|---|---|---|---|
| K1 | Cevaplar API'den: `gemini/gemini-3.5-flash` (ekip kararı 4 Kas'ta `gemini-2.5-flash` idi; o model yeni anahtarlara kapalı). Yedekler sırayla: `gemini/gemini-3.5-flash-lite` (Google'ın 503 "yoğunluk" hatası için), sonra yerel Ollama `gemma3:4b` (internet yoksa). Birincil model ilk kelimeden önce hata verirse sıradaki otomatik devreye girer. `qwen2.5:3b` elendi: tekrar döngüsüne giriyor ve kaynak dışı bilgi uyduruyordu. | Gemini'nin ücretsiz anahtarı kart istemez ve hızlıdır. Yerel model 8 GB RAM'de 30–90 sn sürüyor, ama internetsiz demo için güvence. Ücretsiz katmanda Google verileri model geliştirmede kullanabilir; gönderilen yalnızca ders kaynağı ve soru, öğrenci kimliği gönderilmez. | `.env` içinde `LLM_TUTOR_MODEL` / `LLM_FALLBACK_MODELS` |
| K2 | Embedding `ollama/bge-m3`, 1024 boyut. | Ücretsiz, çok dilli (Türkçe soru → İngilizce kaynak). | Model değişirse kaynaklar yeniden yüklenir (`ingest_pdf.py`). |
| K3 | Hocanın kitapları gelene kadar test kaynağı NIST SP 800-12r1 (kamu malı). | Kalite ölçümüne şimdiden başlamak için. | Belge `is_active=false` yapılır veya silinir. |
| K4 | RAG için yalnızca `documents` ve `chunks` tabloları (migration `0005_content`). Konuşmaları B'nin `tutor_api` modülü saklar (`tutor_conversations`, `tutor_messages`); RAG kendi geçmiş tablosunu tutmaz. | Konuşma kalıcılığı, kota ve idempotency B'nin alanı (handover §4). İlk sürümde konuşma saklanmıyordu; PR #5 ile değişti. | Migration downgrade |
| K5 | Ders erişimi `tutor_api` tarafından kontrol edilir (öğrenci rolü + aktif kayıt); RAG yalnızca o derse bağlı belgelerde arar. | B-04 (`users.keycloak_sub`) ve kayıt yönetimi PR #2–#4 ile geldi. | — |
| K6 | Akışlı cevap (SSE) şimdilik yok; cevap `tutor_api`'nin JSON / 202 + polling düzeniyle gelir. `gateway.stream` korunur. | Tutor HTTP API'si B'nin; sözleşme v1 JSON (§7). İlk sürümdeki ayrı `/tutor/ask/stream` uç noktası, iki paralel API olmasın diye kaldırıldı. | Sözleşmenin akış sürümü B ile birlikte tasarlanır; sesli ikizde cümle bazlı TTS için gerekecek. |
| K7 | B ve C alanındaki değişiklikler ayrı PR ile açılır, ilgili kişi reviewer olur. | Roadmap kuralı. | PR kapatılır. |
| K8 | Kısa takip sorularında (≤8 kelime) arama, önceki kullanıcı sorusuyla birlikte yapılır; geçmişteki eski `[n]` işaretleri silinir. | "Daha detaylı anlat" kendi başına konu içermiyor; eski numaralar yeni kaynaklarla karışıyordu. | `FOLLOW_UP_MAX_WORDS` |
| K9 | Model cevabında geçerli `[n]` kaynak işareti yoksa öğrenciye "bulamadım" gösterilir. `[1, 2]` biçimi de tanınır. | Küçük modeller kaynakta olmayan konuları (ör. SQL injection) genel bilgiden anlatıyordu; kaynaksız cevap doğrulanamaz. | `tutor/service.py::finalize` |
| K10 | `RAG_MIN_SIMILARITY=0.33`. Eşik yalnızca tamamen alakasız soruları (futbol, fotosentez) LLM'e gitmeden eler; kaynakta olmayan güvenlik sorularında karar modeldedir. | Türkçe soru ↔ İngilizce kaynakta doğru sayfanın skoru 0,35'e kadar düşebiliyor, SQL injection gibi kaynak dışı sorular 0,54'e çıkabiliyor; tek eşikle ayrılmıyor. | Hocanın Türkçe kaynakları gelince `run_eval.py --retrieval-only` ile yeniden ölçülür. |
| K11 | PDF metninden her sayfada tekrar eden başlık/altbilgi satırları ve içindekiler satırları atılır. | İçindekiler sayfaları her soruya zayıf eşleşip gerçek içeriğin yerini alıyordu. | `content/parsing.py::strip_boilerplate` |
| K12 | Web uygulaması Next.js 16, Keycloak'a PKCE ile bağlanır (`oidc-client-ts`, token yalnızca sekme ömrü boyunca `sessionStorage`'da). API'ye Next.js `rewrites` ile aynı kökenden gidilir. Sayfa B'nin tutor API'sini kullanır: kayıtlı dersler, sunucuda saklanan sohbetler, üç mod, `202` gelirse sorgulama. | Tarayıcıda gizli anahtar yok; CORS ayarı gerekmez; sekme kapanınca oturum biter (ortak sınıf bilgisayarı). | `frontend/` |
| K13 | Realm'deki audience mapper anahtarı `access.token.claim` olarak düzeltildi (B alanı). | Eski anahtar yüzünden token'da `aud=portal-api` yoktu, tüm API çağrıları 401 dönüyordu. | Tek satır; `seed-demo-users.sh` mevcut kurulumları da onarır. |
| K14 | Bulut modellerine `reasoning_effort=low` ve çıktı sınırına +1024 token düşünme payı verilir (`LLM_REASONING_EFFORT`, `LLM_REASONING_TOKEN_HEADROOM`); yerel modele verilmez. | Gemini 3 cevaptan önce gizli "düşünme" yapıyor ve bu token'lar 1200'lük sınırı yiyordu. Değerlendirmede 7 hatanın 6'sı buydu: metin kaynak işaretinden önce kesilince K9 kuralı "bulamadım" gösterdi. | `.env` içinde `LLM_REASONING_EFFORT=` (boş) |
| K15 | RAG, B'nin `TutorProvider` portuna adapter olarak bağlanır (`app/tutor/provider.py`, `TUTOR_PROVIDER_MODE=rag`). Cevaptaki `[n]` işaretleri atıf listesinin sırasına göre 1..k yeniden numaralanır. Üç mod (`explain_topic`, `answer_question`, `practice_question`) prompt v3'e sunucu etiketi olarak gider. | Handover §6: A ayrı HTTP sunucusu veya uç nokta açmaz. `SourceReference` sıra numarası taşımadığı için numaralar listeyle eşleşmeliydi. | `TUTOR_PROVIDER_MODE=unconfigured` |
| K16 | Demo dersi `scripts/seed_demo_course.py` ile kurulur: `ogrenci1` ve `hoca` profilleri Keycloak `sub`'ına bağlanır, `SG-DEMO` dersi açılır, öğrenci kaydedilir, derse bağlı olmayan kaynaklar derse bağlanır. | Kayıt API'si Keycloak yönetici servis hesabı istiyor; sınıf demosu bu kurulum olmadan çalışmalı. RAG yalnızca öğrencinin dersindeki belgelerde aradığı için kaynakların derse bağlanması şart. | Ders ve kayıt satırları silinir; belgelerin `course_id`'si boşaltılır. |
| K17 | Sesli ikizin ilk hali yerel ve genel sesle çalışır: konuşma → yazı `faster-whisper small` (int8, CPU), yazı → konuşma Piper `tr_TR-dfki-medium`. Port/adapter (`app/voice/ports.py`): Hoca'nın klonlanmış sesi aynı `TextToSpeech` arayüzüyle bağlanır. Öğrencinin kaydı metne çevrilip mesaj kutusuna yazılır, öğrenci kontrol edip gönderir. Ses yalnızca öğrencinin kendi tamamlanmış cevapları için üretilir; `[n]` ve markdown okunmaz. | Rıza ve kayıt gelene kadar hattı kurmak için biyometrik veri gerekmiyor; yerel modeller ücretsiz ve öğrencinin sesi dışarı gitmiyor. 12 sn'lik ses: STT ~2,5 sn, TTS ~1,5 sn (8 GB Mac). | `.env`: `VOICE_*_PROVIDER=none` |
| K18 | Öğrenci her cevabı 👍/👎 ile değerlendirebilir; oy `tutor_messages.feedback` (-1/1) ve `feedback_at` sütunlarında tutulur (migration `0006_message_feedback`). Oy geri alınabilir. | Mimari §6.2 cevap kalitesi verisi istiyor; Hoca'nın kaynakları geldiğinde zayıf cevapları bulmanın en ucuz yolu. Ayrı tablo yerine sütun: bir cevaba tek öğrenci (sahibi) oy verebiliyor. | Migration downgrade |

## Başarı ölçütleri (demo makinesinde)

- 30 soruluk test seti (20 cevaplanabilir, 10 kaynak dışı): doğru parça ilk 6'da ≥ %80; kaynak dışında "bulamadım" ≥ %80; doğru sayfa ≥ %70.
- İlk kelime ≤ 5 sn.
- Tek komutla açılır, internetsiz çalışır.
