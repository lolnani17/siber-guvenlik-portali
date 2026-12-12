# Hoca'nın konuşan avatarı (dijital ikiz, aşama 3b)

Öğrenci tamamlanmış bir tutor cevabının yanında "Videolu dinle" der. Backend cevabı sese çevirir
(ses modülünün `TextToSpeech`'i), Hoca'nın portresini bu sesle konuşturur ve MP4 döner. Kod:
`backend/app/twin/`. Karar: `docs/decisions.md` K23.

**Rıza olmadan hiçbir adım başlamaz.** Görüntü biyometrik kişisel veridir (KVKK, mimari §10.1).
Ses rızası yüz için yeterli değildir: rıza kaydında ayrıca `twin_video` kapsamı olmalıdır.

## 1. Neden GPU

| Makine | 12 sn'lik cevap için SadTalker süresi |
| --- | --- |
| Apple M2, 8 GB, CPU | 30 dk'dan fazla (2026-12-06 denemesi, bitmeden durduruldu) |
| RTX 4060 dizüstü, 8 GB VRAM, CUDA | 7,5 sn ses: 56 sn (crop, enhancer yok) / 110 sn (crop + gfpgan). 37,7 sn ses (611 karakter): 192 sn / 489 sn. Ayrıntı §4. (2026-12-06) |

Bu yüzden avatar, GPU'lu Windows makinesinde **portalın kendi backend'iyle aynı uygulama içinde**
çalışır. Ayrı bir servis, port ya da kuyruk yoktur. SadTalker eski torch/numpy sürümleri
istediği için kendi Python ortamındadır. Backend her video için onu ayrı bir süreç olarak
başlatır, aynı anda tek video üretir.

## 2. Rıza kaydı ve portre

Rıza kaydı, `docs/voice-clone.md` §1'deki dosyadır. Yüz için `scopes` listesine `twin_video`
eklenir. Bu, imzalı formun Hoca'nın görüntüsünün yapay zekâyla konuşturulmasını açıkça
kapsadığı durumda yapılır:

```json
{
  "speaker": "Şeref Hoca",
  "course_id": "<izinli-ders-uuid>",
  "teacher_user_id": "<ogretmen-portal-profil-uuid>",
  "signed_on": "2026-11-20",
  "document_ref": "İmzalı rıza formu, arşiv no 12",
  "scopes": ["tutor_answers", "twin_video"],
  "expires_on": "2027-06-30",
  "withdrawn_on": null
}
```

`course_id` ve `teacher_user_id`, imzalı iznin kapsadığı dersi ve o dersin sahibi
öğretmenin **portal profil UUID'sini** belirtir. Her iki alan zorunludur. Öğrencinin
aktif kaydı ile veritabanındaki güncel ders sahibi her istekte denetlenir.
Klon ses ve avatar birlikte kullanıldığında ders, öğretmen ve konuşmacı bilgileri
eşleşmelidir. Farklı medya veya ders için izin kaydıyla birlikte yetkili varlıkları
yapılandırıp sağlayıcıyı yeniden başlatın. Geri çekme için yeniden başlatma gerekmez.

- **Geri çekme:** `withdrawn_on` alanına tarih yazmak yeterli. Bir sonraki videodan itibaren
  avatar üretilmez, yeniden başlatma gerekmez.
- **Portre ve rıza dosyası Git'e girmez:** ikisi de `twin-data/` klasöründe tutulur. Bu klasör
  `.gitignore`'dadır. Dosyalar mesajla ya da PR'la paylaşılmaz.
- **İyi portre:** yüz tam karşıdan, iyi ışık, ağız kapalı ya da hafif gülümseme, yüz en az
  ~512 px. 200 px'lik küçük fotoğraf çalışır ama bulanık çıkar.

## 3. Windows + RTX 4060 kurulumu (PowerShell)

Gerekenler: NVIDIA sürücüsü (`nvidia-smi` çalışmalı), Git, `uv`, ffmpeg.

```powershell
winget install --id Gyan.FFmpeg -e        # sonra yeni bir terminal açın; ffmpeg -version
winget install --id astral-sh.uv -e
nvidia-smi                                # RTX 4060 ve sürücü sürümü görünmeli

New-Item -ItemType Directory -Force C:\twin | Out-Null
Set-Location C:\twin
git clone --depth 1 https://github.com/OpenTalker/SadTalker.git
Set-Location C:\twin\SadTalker
uv venv --python 3.10 venv
$env:VIRTUAL_ENV = "C:\twin\SadTalker\venv"
# CUDA 11.8 derlemesi RTX 40 serisini (sm_89) destekler.
uv pip install torch==2.0.1 torchvision==0.15.2 torchaudio==2.0.2 --index-url https://download.pytorch.org/whl/cu118
uv pip install numpy==1.23.4 face_alignment==1.3.5 imageio==2.19.3 imageio-ffmpeg==0.4.7 `
  librosa==0.9.2 numba resampy==0.3.1 pydub==0.25.1 scipy==1.10.1 kornia==0.6.8 tqdm `
  yacs==0.1.8 pyyaml joblib==1.1.0 scikit-image==0.19.3 basicsr==1.4.2 facexlib==0.3.0 `
  gfpgan av safetensors "setuptools<70"
.\venv\Scripts\python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

Son komut `True NVIDIA GeForce RTX 4060 ...` yazmalı. `False` yazarsa sürücü ya da torch'un CUDA
derlemesi yanlıştır; devam etmeyin.

Model dosyaları (~1,3 GB; 512 px modeli 8 GB VRAM'e ağır geldiği için indirilmez):

```powershell
Set-Location C:\twin\SadTalker
New-Item -ItemType Directory -Force checkpoints, gfpgan\weights | Out-Null
$st = "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc"
$fx = "https://github.com/xinntao/facexlib/releases/download"
$files = @{
  "checkpoints\mapping_00109-model.pth.tar"      = "$st/mapping_00109-model.pth.tar"
  "checkpoints\mapping_00229-model.pth.tar"      = "$st/mapping_00229-model.pth.tar"
  "checkpoints\SadTalker_V0.0.2_256.safetensors" = "$st/SadTalker_V0.0.2_256.safetensors"
  "gfpgan\weights\alignment_WFLW_4HG.pth"        = "$fx/v0.1.0/alignment_WFLW_4HG.pth"
  "gfpgan\weights\detection_Resnet50_Final.pth"  = "$fx/v0.1.0/detection_Resnet50_Final.pth"
  "gfpgan\weights\parsing_parsenet.pth"          = "$fx/v0.2.2/parsing_parsenet.pth"
  "gfpgan\weights\GFPGANv1.4.pth"                = "https://github.com/TencentARC/GFPGAN/releases/download/v1.3.0/GFPGANv1.4.pth"
}
foreach ($f in $files.Keys) { if (-not (Test-Path $f)) { Invoke-WebRequest $files[$f] -OutFile $f } }
```

## 4. Tek başına deneme (portaldan önce)

Önce SadTalker'ın bu makinede çalıştığını ve süresini görün. Ses olarak herhangi bir kısa Türkçe
WAV kullanılabilir (portalın Piper sesiyle ya da telefonla kaydedilmiş bir cümle):

```powershell
Set-Location C:\twin\SadTalker
Measure-Command {
  .\venv\Scripts\python inference.py --driven_audio C:\twin\deneme.wav `
    --source_image <repo>\twin-data\<portre>.jpg --result_dir C:\twin\out `
    --still --preprocess crop --size 256
}
```

Video `C:\twin\out\<tarih>.mp4` olarak çıkar. Süreyi ve sonucu §1'deki tabloya yazın. Video
kalitesi kötüyse önce portreyi iyileştirin. Sonra `--enhancer gfpgan` (daha net, ~2,5 kat yavaş)
ve `--size 512` deneyin. 512'de VRAM yetmezse 256'ya dönün.

### RTX 4060 ölçümleri (2026-12-06)

`--size 256 --still`, Piper `tr_TR-dfki-medium` sesi, mevcut 192×262 portre. VRAM tepesi her
ayarda ~3,0-3,1 GB (8 GB'ın yarısından az).

| Ayar | 7,5 sn ses | 37,7 sn ses (611 karakter) | Çıktı | Not |
| --- | --- | --- | --- | --- |
| full + gfpgan | 133 sn | ölçülmedi | 384×528 | Boy portresi; yüz karede küçük |
| crop + gfpgan | 110 sn | **489 sn** | 512×512 | En net; 300 sn zaman aşımını uzun cevapta aşar |
| full, enhancer yok | 55 sn | ölçülmedi | 192×262 | Yüz çok küçük, dudak seçilmez |
| crop, enhancer yok | 56 sn | **192 sn** | 256×256 | Yüz görünür, bulanık; zaman aşımına sığar |

Süre sesin uzunluğuyla doğrusal artıyor: sabit ~16-22 sn (model yükleme) + ses saniyesi başına
~4,5 sn (enhancer yok) ya da ~12,5 sn (gfpgan). gfpgan yüz başına 3,6 kare/sn işliyor; asıl
darboğaz o. Piper ~16 karakter/sn konuşuyor, yani `TWIN_MAX_CHARS=600` ≈ 37 sn ses.

Sonuç: ilk varsayılan (`full` + `gfpgan` + 600 karakter) bu GPU'da uzun cevapta 300 sn zaman
aşımını aşıyordu. **Seçilen varsayılan (2026-12-06, Developer A): `crop`, enhancer yok, 300
karakter** (~19 sn ses → ~1,5 dk video). Yüz biraz bulanık; asıl düzeltme büyük bir portredir.
Portre iyileşince `gfpgan` yeniden denenebilir; o zaman `TWIN_MAX_CHARS` ~250'ye inmelidir.

## 5. Portala bağlama

Backend README'deki gibi bu makinede kurulur (`backend/.venv`). Ses çıkışı açık olmalıdır:
avatar cevabı önce sese çevirir. Ses klonu hazır değilse Piper'ın genel sesi kullanılır, etiket
bunu söyler. Repo kökündeki `.env`:

```dotenv
VOICE_TTS_PROVIDER=piper
TWIN_PROVIDER=sadtalker
TWIN_CONSENT_FILE=C:\yol\repo\twin-data\riza.json
TWIN_SOURCE_IMAGE=C:\yol\repo\twin-data\portre.jpg
TWIN_SADTALKER_DIR=C:\twin\SadTalker
TWIN_SADTALKER_PYTHON=C:\twin\SadTalker\venv\Scripts\python.exe
TWIN_SADTALKER_SIZE=256
TWIN_SADTALKER_PREPROCESS=crop
TWIN_SADTALKER_STILL=true
TWIN_SADTALKER_ENHANCER=none
TWIN_SADTALKER_WORKER=true
TWIN_RENDER_TIMEOUT_SECONDS=300
TWIN_MAX_CHARS=300
TWIN_REQUESTS_PER_MINUTE=2
```

Başlangıçta bir ayar eksikse, rıza geçersizse ya da dosya bulunamazsa backend
`twin_disabled` uyarısını gerekçesiyle loglar ve avatarı hiç sunmaz. Uygulamanın geri kalanı
çalışmaya devam eder.

### SadTalker'ı yüklü tutmak (`TWIN_SADTALKER_WORKER`)

Varsayılan (`false`): her video için SadTalker yeni bir süreç olarak başlar ve her seferinde
import, modeller ve portre için ~18 sn harcar. `true`: backend açılırken arka planda tek bir
SadTalker süreci başlar (`backend/app/twin/sadtalker_worker.py`, SadTalker'ın kendi Python'unda),
modelleri ve portreyi bir kez yükler, videoları sırayla üretir.

| RTX 4060, 7,5 sn ses, crop, enhancer yok | Süre |
| --- | --- |
| Her video için yeni süreç (`false`) | 55-62 sn |
| Yüklü süreç (`true`), ısındıktan sonra | 34 sn |

- Isınma ~18 sn sürer; o sırada gelen ilk istek ısınmanın bitmesini bekler.
- Süreç GPU'da ~1,6 GB tutar; avatar kullanılmasa da bellekte kalır.
- Çöken ya da zaman aşımına düşen süreç öldürülür, sonraki istekte yenisi başlar.
- Süreç stdin'i kapanınca çıkar: backend kapanınca (zorla kapatılsa da) o da kapanır, GPU'da
  sahipsiz süreç kalmaz (Windows'ta denendi).
- Portre değişirse backend yeniden başlatılmalıdır (portre yalnız açılışta hazırlanır).

## 6. API

Uçların ikisi de `student` rolü ister. Hata kontrollerinin sırası ses uçlarındakiyle aynıdır:
401 → 403 → 429 → 503 → 404.

- `GET /api/v1/twin/config?course_id=<uuid>` → `{"video_output": bool, "video_label": str|null, "voice_label": str|null}`.
  Arayüz iki etiketi de videonun yanında gösterir.
- `GET /api/v1/twin/messages/{message_id}/video` → `video/mp4`. Video cevabın sesini içerir.
  Yalnız çağıranın kendi tamamlanmış cevabı için çalışır; başkasının cevabı, soru mesajı ya da
  olmayan kayıt aynı `404`'ü döner. `TWIN_MAX_CHARS`'tan uzun cevap cümle sonundan kesilir ve
  `X-Twin-Truncated: true` başlığı döner. Yanıtlar `Cache-Control: no-store`'dur.
- İstek, video üretilene kadar açık kalır (RTX 4060'ta 300 karakterlik cevap için ~1,5 dk). Akışlı ya da arka plan
  işi sürümü mimari §10.3 hedefleri için sonraki adımdır.

## 7. Lisanslar

- **SadTalker:** kod Apache-2.0.
- **GFPGAN (yüz iyileştirme):** Apache-2.0. Kullandığı facexlib modellerinin lisansları ayrıca
  kontrol edilmelidir.
- Ticari olmayan akademik pilot için engel görülmedi. Kurum dışı ya da ticari kullanımdan önce
  lisanslar yeniden değerlendirilmelidir.

## 8. Yayından önce

- Hoca örnek videoları izleyip onaylamalı. Onaylamadığı görüntü yayına çıkmaz.
- `withdrawn_on` yazılınca avatarın durduğu bir kez canlıda denenmeli.
- Etiket her videonun yanında görünmeli; mimari §10.1'deki ibare etikette yer alır.
