# Hoca'nın sesi: kayıtlar gelince yapılacaklar

Ses klonu dışında sesli ikizin her parçası hazırdır: konuşma → yazı, cevabın sesli okunması, sesli sohbet, kota ve etiket. Bu belge, Hoca'nın sesini takmak için kalan adımları sırayla anlatır. **Yazılı rıza olmadan hiçbir adım başlamaz.** Ses biyometrik kişisel veridir (KVKK, mimari §10.1).

## 1. Rıza

Hoca'nın imzaladığı formda en az şunlar olmalı:
- Kim: ad soyad.
- Neye izin verildiği: tutor cevaplarının okunması (`tutor_answers`), ders anlatımı (`lectures`).
- Süre: bitiş tarihi ya da "geri çekilene kadar".
- Geri çekme hakkı ve nasıl kullanılacağı.
- Kayıtların ve modelin nerede saklanacağı ve kimlerin erişeceği.

İmzalı form kurumda saklanır. Uygulama yalnız aşağıdaki kayıt dosyasını görür. Dosya Git'e girmez, `VOICE_CLONE_CONSENT_FILE` bu dosyayı gösterir:

```json
{
  "speaker": "Şeref Hoca",
  "course_id": "<izinli-ders-uuid>",
  "teacher_user_id": "<ogretmen-portal-profil-uuid>",
  "signed_on": "2026-11-20",
  "document_ref": "İmzalı rıza formu, arşiv no 12",
  "scopes": ["tutor_answers"],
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

- **Geri çekme:** `withdrawn_on` alanına tarih yazmak yeterli. Bir sonraki cevaptan itibaren klon ses üretilmez, uygulamayı yeniden başlatmak gerekmez.
- **Kayıt yoksa ya da geçersizse:** klon ses hiç açılmaz. Uygulama genel sesle de devam etmez, ses düğmeleri gizlenir; yanlış ses çalınmaz.

## 2. Kayıtlar

Hoca'dan istenen:
- **Temiz konuşma:** toplam en az 30 dakika. Sessiz oda, aynı mikrofon, ağza 15-20 cm mesafe, kulaklık mikrofonu ya da masa mikrofonu.
- **Ders kayıtları:** 2-3 ders. Üslubu yakalamak için; temizse eğitimde de kullanılır.
- **Format:** WAV ya da yüksek kaliteli M4A, en az 22,05 kHz. Telefon sesli notu da olur, ama oda sessiz olmalı.

Kayıtları repo dışında ya da `voice-data/` klasöründe tutun; bu klasör Git'te yok sayılır.

## 3. Kalite kontrolü ve eğitim seti

```sh
cd backend
.venv/bin/python scripts/voice_dataset.py check ../voice-data/kayitlar
.venv/bin/python scripts/voice_dataset.py build ../voice-data/kayitlar ../voice-data/set
```

- **`check`:** Her dosya için süreyi, örnekleme hızını, kesilmeyi (kayıt seviyesi fazla yüksek), kısıklığı ve arka plan gürültüsünü ölçer. Hangi dosyanın neden yeniden kaydedilmesi gerektiğini ve hedef 30 dakikaya ne kadar kaldığını yazar.
- **`build`:** Yalnız kontrolden geçen kayıtları kullanır. Yerel Whisper ile metne çevirir, cümle sonlarından 2-12 sn'lik parçalara böler ve `wavs/*.wav` ile `metadata.csv` (`parça|metin`) yazar. Çoğu klonlama aracı bu düzeni okur.
- **`metadata.csv` elle kontrol edilmeli.** Whisper İngilizce terimleri yanlış yazabilir ("Phishing" → "Fishing"); hatalı metinle eğitilen ses yanlış okur.

Eşikler: en az 22,05 kHz, kesilme < %0,1, tepe > −12 dBFS, gürültü < −50 dBFS, konuşma/gürültü farkı > 25 dB. Bu değerler sentetik ses ve tek bir sentez örneğiyle denendi; Hoca'nın ilk kayıtlarında gerekirse ayarlanmalı.

## 4. Motoru seçip takmak

Karar ücret, lisans ve KVKK'ya bağlı; seçenekler:

| Seçenek | Artı | Eksi |
|---|---|---|
| ElevenLabs | Türkçe kalitesi en iyi, kolay | Ücretli; kayıt ve metin yurt dışına gider, KVKK onayı gerekir |
| Yerel açık kaynak (XTTS-v2, F5-TTS) | Ücretsiz, veri bilgisayardan çıkmaz | 8 GB Mac'te yavaş; bazı modellerin lisansı ticari kullanıma kapalı |

Seçilen motor `backend/app/voice/clone.py` içinde `VoiceCloneEngine` arayüzünü uygulamalı ve `ENGINES` sözlüğüne bir adla kaydedilmeli. Rota, kota, rıza kontrolü ve etiket olduğu gibi kalır. Ardından `.env`:

```sh
VOICE_TTS_PROVIDER=clone
VOICE_CLONE_ENGINE=<kayıtlı ad>
VOICE_CLONE_CONSENT_FILE=/güvenli/yol/rıza.json
```

### Seçilen: XTTS-v2, yerel (Developer A, 2026-12-06)

Gerekçe: Türkçeyi doğrudan destekliyor; GPU makinesinde (RTX 4060) çalışıyor, Hoca'nın sesi
bilgisayardan çıkmıyor; sesi kısa bir kayıttan eğitim yapmadan (zero-shot) öğreniyor. İlk
deneme Hoca'nın 98 sn'lik bir sesli mesajıyla yapıldı; daha uzun ve temiz kayıt kaliteyi artırır.
**Lisans:** XTTS-v2 ağırlıkları Coqui Public Model License altında, yalnız ticari olmayan
kullanım. Proje ticari kullanıma geçerse motor yeniden seçilmeli.

Kod: `backend/app/voice/xtts.py` (motor), `backend/app/voice/xtts_worker.py` (XTTS ortamında
çalışan, modeli yüklü tutan süreç; protokol `backend/app/voice/process_worker.py`). Sesin
parmak izi açılışta bir kez çıkarılır.

Kurulum (Windows, PowerShell), repo dışında kendi ortamında:

```powershell
New-Item -ItemType Directory -Force C:\twin\xtts | Out-Null
Set-Location C:\twin\xtts
uv venv --python 3.11 venv
$env:VIRTUAL_ENV = "C:\twin\xtts\venv"
uv pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121
uv pip install "coqui-tts>=0.24,<0.26" "transformers<4.47"
```

Referans kayıt: mono WAV, sessizlikler kırpılmış, `voice-data/` içinde (Git dışında). Örnek:

```powershell
ffmpeg -i kayit.ogg -ac 1 -ar 22050 -af "highpass=f=70,silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.6:stop_threshold=-45dB,loudnorm=I=-20:TP=-2:LRA=11" voice-data\referans\hoca.wav
```

`.env`:

```dotenv
VOICE_TTS_PROVIDER=clone
VOICE_CLONE_ENGINE=xtts
VOICE_CLONE_CONSENT_FILE=C:\yol\repo\twin-data\riza.json
VOICE_XTTS_PYTHON=C:\twin\xtts\venv\Scripts\python.exe
VOICE_XTTS_REFERENCE=C:\yol\repo\voice-data\referans
```

`VOICE_XTTS_REFERENCE` tek bir WAV, `;` ile ayrılmış birkaç WAV ya da WAV'ların durduğu bir
klasör olabilir. Rıza kaydında `tutor_answers` kapsamı olmalı; avatar da bu sesi kullanır, o
yüzden avatar için ayrıca `twin_video` gerekir. Bir ayar eksikse backend `voice_clone_disabled`
uyarısını loglar ve ses (dolayısıyla avatar) kapalı kalır.

## 5. Yayından önce

- **Etiket:** Öğrenci her cevabın yanında "Şeref Hoca sesinin yapay zekâyla üretilmiş kopyası" görür. Etiket rıza kaydındaki addan gelir.
- **Hoca'nın onayı:** Hoca örnek cevapları dinleyip onaylamalı. Onaylamadığı ses yayına çıkmaz.
- **Geri çekme denemesi:** `withdrawn_on` yazılınca sesin durduğu bir kez canlıda denenmeli.
