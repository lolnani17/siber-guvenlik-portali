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
| 2 | Programlar (Python 3.12, uv, FFmpeg, Docker, Ollama) | Sürüyor |
| 3 | Repo, `feature/twin-avatar` | Tamam |
| 4 | Özel dosyalar yerine kondu | Tamam (Piper modeli henüz yok) |
| 5 | SadTalker + CUDA torch + modeller | Bekliyor |
| 6 | Rıza dosyası (`twin_video`) | Bekliyor — imzalı form bilgisi gerekli |
| 7 | Docker (Postgres, Keycloak) + Ollama modelleri | Bekliyor |
| 8 | Backend venv + `[voice]` + alembic + pytest | Bekliyor |
| 9 | SadTalker tek başına ölçüm | Bekliyor |
| 10 | `TWIN_*` ayarları, backend | Bekliyor |
| 11 | Demo kullanıcıları, ders, kaynak PDF | Bekliyor |
| 12 | Frontend | Bekliyor |
| 13 | Uçtan uca "Videolu dinle" + rıza geri çekme | Bekliyor |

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
| Ollama | 0.40.21 | Kuruluyor |
| Docker Desktop | — | Sırada (WSL 2 + yeniden başlatma gerekecek) |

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
