# Siber Güvenlik Öğrenme Portalı — Üçüncü Taraf Lisans ve Uyumluluk Denetimi

- **Tarih:** 2026-12-16
- **Referans Sürüm:** `main` (`93d4cbd`) / `chore/final-release-hardening`
- **Amaç:** Public repository ve kitap bölümü teslimi öncesinde proje kaynak kodu, üçüncü taraf yazılım bağımlılıkları, yapay zekâ model ağırlıkları ve özel ders/biyometrik materyallerin lisans sınırlarını ayrıştırmak ve proje lisansı için gerekçeli öneri sunmak. *(Ekip onayı olmadan `LICENSE` dosyası oluşturulmamıştır.)*

---

## 1. Dört Ayrı Lisans Katmanı

Bu projede tek bir lisans her katmanı kapsamaz; public release ve README'de şu dört katman açıkça ayrılmalıdır:

1. **Proje Kaynak Kodu (Bu Repository):** Ekibin yazdığı FastAPI, Next.js, migration, test ve dokümantasyon kodu. Seçilecek açık kaynak lisansı (`LICENSE`) yalnızca bu katmanı kapsar.
2. **Üçüncü Taraf Yazılım Bağımlılıkları:** `backend/requirements.lock`, `frontend/package-lock.json` ve Docker imajlarıyla gelen kütüphaneler/servisler (kendi lisanslarına tabidir; **PyMuPDF AGPL-3.0** ağ hizmeti yükümlülüğü taşır).
3. **Yapay Zekâ Model Ağırlıkları ve Checkpoint'ler:** Depoya dahil edilmeyen, çalışma zamanında indirilen/bağlanan modeller (`XTTS-v2`, `SadTalker`, `GFPGAN`, `facexlib`, `Qwen2.5`, `BGE-M3`, `Piper`, `faster-whisper`). **Özellikle XTTS-v2 (CPML) ticari kullanıma kapalıdır.**
4. **Özel Materyaller (Public Release Dışında):** Öğretim üyesinin gerçek fotoğrafı, referans sesi, üretilen dijital ikiz videoları, rıza (consent) kayıtları ve gerçek ders PDF'leri. Bu varlıkların uygulama içi kullanım izni **kamuya dağıtım izni değildir**; repoya ve release paketlerine dahil edilmezler.

---

## 2. Bileşen Bazlı Lisans Envanteri

| Bileşen | Kullanılan Sürüm / Kapsam | Lisans | Resmi Kaynak | Proje / Ticari / Dağıtım Etkisi |
|---|---|---|---|---|
| **PyMuPDF (`pymupdf` / `fitz`)** | `1.28.2` (zorunlu backend bağımlılığı, `backend/app/content/parsing.py`) | **GNU AGPL-3.0** (veya ticari Artifex lisansı) | https://github.com/pymupdf/PyMuPDF/blob/main/COPYING | **KRİTİK COPYLEFT:** Doğrudan Python import ile birleşik ağ hizmeti oluşturur. AGPL-3.0 §13 gereği bu kodu barındıran ağ hizmetinin kaynak kodu da AGPL-3.0 altında paylaşılmalıdır; MIT/Apache-2.0 ile çakışır (aşağıda §3). |
| **XTTS-v2 (`coqui-tts`)** | `coqui-tts >=0.24,<0.26` + `xtts_v2` ağırlıkları (opsiyonel yerel worker, repo dışı) | **Coqui Public Model License (CPML) 1.0.0** (kod: MPL-2.0) | https://coqui.ai/cpml | **Yalnızca ticari olmayan (non-commercial) kullanım.** Ticari kullanım için lisans veya motor değişikliği zorunludur. Ağırlıklar depoda dağıtılmaz. |
| **SadTalker** | OpenTalker/SadTalker checkout + `v0.0.2-rc` checkpoint'leri (opsiyonel yerel worker) | Kod: **Apache-2.0**; ağırlıklar/alt bileşenler akademik/araştırma amaçlı | https://github.com/OpenTalker/SadTalker/blob/main/LICENSE | Kod Apache-2.0 uyumlu; checkpoint'ler depoda dağıtılmaz. Kurum dışı/ticari dağıtım öncesi alt ağırlık lisansları ayrıca doğrulanmalıdır. |
| **GFPGAN & `facexlib` ağırlıkları** | `gfpgan` (`GFPGANv1.4.pth`), `facexlib 0.3.0` (`alignment_WFLW_4HG`, `detection_Resnet50_Final`, `parsing_parsenet`) | GFPGAN kodu: **Apache-2.0**; `facexlib`: **MIT**; eğitim veri seti türev ağırlıkları (WFLW/CelebA vb.) **ticari olmayan/araştırma** kısıtı taşıyabilir | https://github.com/TencentARC/GFPGAN/blob/master/LICENSE · https://github.com/xinntao/facexlib/blob/master/LICENSE | Varsayılan ayarımızda `TWIN_SADTALKER_ENHANCER=none` (kapalı) olsa da SadTalker yüz hizalama için `facexlib` ağırlıklarını kullanır; ağırlıklar depoda dağıtılmaz. |
| **Qwen2.5 (`qwen2.5:3b`)** | Ollama yerel LLM (3B varyantı) | **Qwen Research License** *(Not: 3B varyantı Apache-2.0 değil, Qwen Research License altındadır; 7B/14B/32B Apache-2.0'dır)* | https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE | **3B modeli yalnızca araştırma/ticari-olmayan kullanıma açıktır.** Ticari kullanımda Apache-2.0 olan başka bir varyanta (`qwen2.5:7b` vb.) geçilmelidir. Depoda ağırlık dağıtılmaz. |
| **BGE-M3 (`bge-m3:latest`)** | Ollama yerel embedding modeli (`1024` boyut) | **MIT License** | https://huggingface.co/BAAI/bge-m3/blob/main/LICENSE | Ticari ve akademik kullanıma açık; uyumluluk engeli yok. |
| **Piper TTS & Türkçe ses modeli** | `piper-tts >=1.3,<2.0` + `tr_TR-dfki-medium` (opsiyonel `[voice]`) | Piper kodu: **MIT**; `tr_TR-dfki-medium` (DFKI/Thorsten türevi model kartı): **CC0 / MIT / açık ses lisansı** (model kartına göre kontrol edilmeli) | https://github.com/rhasspy/piper/blob/master/LICENSE.md · https://huggingface.co/rhasspy/piper-voices | Kod MIT uyumlu; ses modelleri repo dışında (`backend/models/piper/`) tutulur. |
| **faster-whisper** | `faster-whisper >=1.1,<2.0` + Whisper `small` (opsiyonel `[voice]`) | Kod ve OpenAI Whisper ağırlıkları: **MIT License** (`ctranslate2`: MIT) | https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE · https://github.com/openai/whisper/blob/main/LICENSE | Ticari ve akademik kullanıma açık; uyumluluk engeli yok. |
| **LiteLLM** | `1.108.1` (backend gateway) | **MIT License** (çekirdek açık kaynak; kurumsal/enterprise klasörü ayrı ticari lisanslı) | https://github.com/BerriAI/litellm/blob/main/LICENSE | Yalnızca MIT çekirdek `acompletion` / `aembedding` kullanılır; uyumluluk engeli yok. |
| **FastAPI** | `0.162.0` (backend framework) | **MIT License** | https://github.com/fastapi/fastapi/blob/master/LICENSE | Uyumluluk engeli yok. |
| **Next.js** | `16.4.5` (frontend framework) | **MIT License** | https://github.com/vercel/next.js/blob/canary/license.md | Uyumluluk engeli yok. |
| **Keycloak** | `quay.io/keycloak/keycloak:26.3.3` (ayrı konteyner servisi) | **Apache-2.0** | https://github.com/keycloak/keycloak/blob/main/LICENSE.txt | Ayrı süreç/konteyner olarak çalışır; uyumluluk engeli yok. |
| **PostgreSQL & pgvector** | `pgvector/pgvector:0.8.7-pg16` (ayrı konteyner servisi) | **PostgreSQL License** (BSD/MIT benzeri izinli lisans) | https://www.postgresql.org/about/licence/ · https://github.com/pgvector/pgvector/blob/master/LICENSE | Uyumluluk engeli yok. |
| **NIST SP 800-12r1 (eval referansı)** | `backend/evals/nist_tr.jsonl` soru referans kaynağı | **Public Domain** (ABD federal hükümet yayını, 17 U.S.C. §105; alıntı/atıf önerilir) | https://csrc.nist.gov/pubs/sp/800/12/r1/final | Kamuya açık değerlendirme referansı olarak sorunsuz; tam PDF depoda dağıtılmamaktadır. |

---

## 3. Proje Lisansı Seçeneklerinin Karşılaştırması (MIT vs. Apache-2.0 vs. AGPL-3.0)

| Seçenek | Mevcut Kodla Uyumluluk | Değerlendirme |
|---|---|---|
| **GNU AGPL-3.0** | **Doğrudan Uyumlu (Mevcut `pymupdf` ile tek çelişkisiz seçenek)** | `backend/app/content/parsing.py` doğrudan `pymupdf` (`AGPL-3.0`) import eder. Proje kaynağı AGPL-3.0 ile lisanslanırsa tüm MIT/Apache-2.0/PostgreSQL bağımlılıklarıyla hukuken tek yönlü uyumlu olur (MIT ve Apache-2.0 → GPLv3/AGPLv3 ile uyumludur). Akademik ve açık kaynak kitap bölümü yayını için ek kod değişikliği gerektirmez. |
| **Apache-2.0** | **PyMuPDF varken UYUMSUZ** *(PyMuPDF kaldırılırsa en güçlü izinli seçenek)* | Apache-2.0 patent koruması sunar ve Keycloak/SadTalker ile uyumludur; ancak `pymupdf` (`AGPL-3.0`) doğrudan import edildiği sürece dağıtılan birleşik backend AGPL-3.0 koşullarına tabidir. Apache-2.0 seçmek için `pymupdf` yerine `pypdf` (BSD-3-Clause) veya `pdfminer.six` (MIT) kullanılmalıdır. |
| **MIT** | **PyMuPDF varken UYUMSUZ** *(PyMuPDF kaldırılırsa en basit izinli seçenek)* | Aynı AGPL-3.0 çakışması geçerlidir; ayrıca patent hükmü içermez. |

---

## 4. Gerekçeli Öneri *(Ekip Onayı Bekleniyor)*

- **Kısa vadede (bugünkü kitap bölümü teslimi için, kod değiştirmeden):** Proje kaynak kodu için **GNU AGPL-3.0** önerilir. Mevcut `pymupdf` (`AGPL-3.0`) bağımlılığıyla tek hukuken çelişkisiz seçenektir ve tüm MIT/Apache-2.0/PostgreSQL bağımlılıklarıyla uyumludur.
- **Alternatif (ekip izinli lisans isterse):** İleriki sürümde `backend/app/content/parsing.py` içindeki `pymupdf` bağımlılığı `pypdf` (BSD-3) ile değiştirilip proje **Apache-2.0** olarak lisanslanabilir.
- **Her iki seçenekte de zorunlu açıklama:** README ve `LICENSE` yanında, **XTTS-v2 (CPML)**, **Qwen2.5-3B (Qwen Research License)** ve **SadTalker/GFPGAN ağırlıklarının** depo kapsamı dışında ve **yalnızca ticari olmayan / akademik amaçlı** olduğu; öğretim üyesi medyası, rıza kayıtları ve ders PDF'lerinin public release dışında tutulduğu açıkça belirtilmelidir.
