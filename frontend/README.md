# Web uygulaması (Next.js)

Öğrencinin Keycloak ile giriş yapıp kayıtlı olduğu dersin AI Tutor'una soru sorduğu, hocanın derslerini ve öğrencilerini yönettiği portal arayüzü. Backend'e yalnızca HTTP API üzerinden bağlanır.

## Çalıştırma

```sh
npm ci
npm run dev        # http://localhost:3000
npm test           # vitest: lib/ altındaki birim testleri
npm run lint && npx tsc --noEmit && npm run build
```

Önce repo kökündeki README'ye göre PostgreSQL, Keycloak (`:8080`) ve FastAPI (`:8000`) açılmalı. Yerelde gerçek sağlayıcı yokken `TUTOR_PROVIDER_MODE=mock` ve `APP_ENV=local` ile backend geliştirme yanıtı döndürür; ayar yoksa Tutor `503` verir.

| Değişken | Varsayılan | Ne işe yarar |
| --- | --- | --- |
| `PORTAL_API_URL` | `http://127.0.0.1:8000` | `/api/*` isteklerinin yönlendirildiği FastAPI adresi (sunucu tarafı) |
| `NEXT_PUBLIC_OIDC_ISSUER_URL` | `http://localhost:8080/realms/siber-portal` | Keycloak realm |
| `NEXT_PUBLIC_OIDC_CLIENT_ID` | `portal-web` | PKCE kullanan public client; tarayıcıda gizli anahtar yok |

Tarayıcı yalnızca bu uygulamanın kökenine istek atar; `next.config.ts` `/api`'yi FastAPI'ye yönlendirir, bu yüzden CORS ayarı gerekmez. Access token sekme ömrü boyunca `sessionStorage`'da tutulur ve sessizce yenilenir; sekme kapanınca oturum biter.

Yazı tipleri (`@fontsource-variable/newsreader`, `@fontsource-variable/hanken-grotesk`) pakete gömülüdür; CSP `font-src 'self'` olduğu için dış font CDN'i kullanılmaz.

## Ekranlar

Girişten sonra rol yönlendirir: `teacher`/`admin` → `/hoca`, diğerleri → `/dersler`. Bu sürümde mock ekran yoktur; quiz, analitik, geri bildirim, rıza ve ses/avatar ekranları ilk RAG demosunun kapsamı dışındadır.

| Ekran | Yol | API |
| --- | --- | --- |
| Giriş / çıkış | `/`, `/callback` | Keycloak Authorization Code + PKCE, `GET /api/v1/me` |
| Derslerin (öğrenci) | `/dersler`; tek ders varsa doğrudan açılır, ders yoksa öğrencinin portal ID'sini gösterir | `GET /api/v1/courses/enrolled` |
| AI Tutor (Soru sor / Konu anlat / Alıştırma) | `/ders/[id]/tutor` (`/ders/[id]` buraya yönlenir) | `GET /courses/{id}`, `GET/POST /tutor/conversations`, `GET/POST .../messages` |
| Derslerim (hoca) | `/hoca`; ders oluşturma dahil | `GET /courses/managed`, `POST /courses` |
| Öğrenciler (hoca) | `/hoca/[id]/ogrenciler` (`/hoca/[id]` buraya yönlenir); portal kullanıcı ID'si (UUID) ile ekleme, onaylı çıkarma | `GET/POST/DELETE /courses/{id}/enrollments` |
| Ödevler (hoca) | `/hoca/[id]/odevler`; ödev oluşturma, rubrik, taslağı düzenleme, yayımlama | `GET/POST /courses/{id}/assignments`, `PATCH .../{aid}`, `POST .../{aid}/publish` |
| Ödev kontrolü (hoca) | `/hoca/[id]/odevler/[aid]`; öğrenci listesi, teslim metni, rubrikle taslak puan, onay | `GET .../{aid}/submissions`, `PUT /assignment-submissions/{sid}/grade`, `POST .../grade/approve` |
| Ödevler (öğrenci) | `/ders/[id]/odevler`; metin teslimi, son tarihe ve puanlamaya kadar güncelleme, onaylı not | `GET /courses/{id}/assignments`, `PUT/GET /assignments/{aid}/submissions/me` |

## Tutor sözleşmesine uyum (`docs/contracts/tutor.md`)

- **Gönderme:** `201` yeni ya da başarılı yeniden deneme, `200` bitmiş isteğin tekrarı (başarısız da olabilir), `202` aynı isteğin hâlâ üretildiği anlamına gelir; `202`'de `Retry-After` kadar beklenip mesaj geçmişi sorgulanır.
- **Yeniden deneme:** "Tekrar dene" aynı `client_request_id`'yi yalnız sözleşmenin izin verdiği hata kodlarında yeniden gönderir: `network_error` (yanıt kayboldu), `pending_timeout` (polling süresi doldu), `tutor_rate_limited` (`429`; kota kontrolü satır oluşturmadan önce yapılır), `tutor_provider_unavailable` ve `tutor_provider_rate_limited` (`503`), ayrıca `retryable: true` olan başarısız cevap. `429`/`503` `Retry-After` gönderirse düğme süre dolana kadar pasif kalır ve kalan süre gösterilir. Diğer her hata (`502`, `504`, `409`, `422`, bilinmeyen kodlar ve beklenmeyen istemci hataları) ile `retryable: false` cevaplar terminaldir: düğme yoktur, öğrenci soruyu yeniden yazarak yeni bir tur başlatır (§3).
- **Geçmiş:** Mesajlar 50'lik sayfalarla gelir; `next_before_id` varsa "Önceki mesajları göster" ile `before_id` kullanılarak eski sayfa yüklenir. Sıra turn'e göre, aynı turn'de önce öğrenci mesajıdır.
- **Kaynaklar:** Cevaptaki `[n]`, `citations[n-1]`'i gösterir; kaynak etiketi gerçek `title`, `section`, `page` alanlarından oluşur. `source_found=false` iken sağlayıcının metni olduğu gibi gösterilir ve "eşleşen bölüm bulunamadı" notu eklenir; kaynak uydurulmaz.
- **Mock:** `is_mock=true` cevaplarda her durumda "Geliştirme yanıtı, gerçek AI değil" etiketi görünür. API hatasında hiçbir ekran örnek veriye düşmez.
- **Hatalar:** `401`, `403`, `404`, `409`, `422`, `429`, `502`, `503`, `504` Türkçe mesaja çevrilir. Ders ve kayıt uçları kod göndermediği için bu ekranlarda mesaj HTTP durumuna göre seçilir (ör. kayıtta `404` öğrenci bulunamadı, `409` zaten kayıtlı).

Henüz olmayanlar (backend uç noktası bekleniyor): cevaba geri bildirim, kaynak alıntı metni, kalan soru hakkı, KVKK rıza ekranı, öğrenci arama ile kayıt, hoca materyal yükleme.
