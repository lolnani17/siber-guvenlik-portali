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
  "signed_on": "2026-11-20",
  "document_ref": "İmzalı rıza formu, arşiv no 12",
  "scopes": ["tutor_answers"],
  "expires_on": "2027-06-30",
  "withdrawn_on": null
}
```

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

Motor bilerek seçilmedi. Karar ücret, lisans ve KVKK'ya bağlı:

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

## 5. Yayından önce

- **Etiket:** Öğrenci her cevabın yanında "Şeref Hoca sesinin yapay zekâyla üretilmiş kopyası" görür. Etiket rıza kaydındaki addan gelir.
- **Hoca'nın onayı:** Hoca örnek cevapları dinleyip onaylamalı. Onaylamadığı ses yayına çıkmaz.
- **Geri çekme denemesi:** `withdrawn_on` yazılınca sesin durduğu bir kez canlıda denenmeli.
