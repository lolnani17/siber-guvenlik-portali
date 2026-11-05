# Web uygulaması (Next.js)

Öğrencinin Keycloak ile giriş yapıp kayıtlı olduğu dersin AI tutor'una soru sorduğu, hocanın derslerini ve öğrencilerini yönettiği portal arayüzü.

## Çalıştırma

```sh
npm ci
npm run dev        # http://localhost:3000
npm test           # vitest: lib/ altındaki saf yardımcıların birim testleri
npm run lint && npm run build
```

Backend (`:8000`), Keycloak (`:8080`) ve `TUTOR_PROVIDER_MODE=rag` ile açılmış API gerekir. Hepsini birlikte açmak için repo kökünde `sh scripts/demo.sh`.

| Değişken | Varsayılan | Ne işe yarar |
| --- | --- | --- |
| `PORTAL_API_URL` | `http://127.0.0.1:8000` | `/api/*` isteklerinin yönlendirildiği FastAPI adresi (sunucu tarafı) |
| `NEXT_PUBLIC_OIDC_ISSUER_URL` | `http://localhost:8080/realms/siber-portal` | Keycloak realm |
| `NEXT_PUBLIC_OIDC_CLIENT_ID` | `portal-web` | PKCE kullanan public client; tarayıcıda gizli anahtar yok |

Tarayıcı yalnızca bu uygulamanın kökenine istek atar; `next.config.ts` `/api`'yi FastAPI'ye yönlendirir, bu yüzden CORS ayarı gerekmez. Access token sekme ömrü boyunca `sessionStorage`'da tutulur ve sessizce yenilenir; sekme kapanınca oturum biter.

Yazı tipleri (`@fontsource-variable/newsreader`, `@fontsource-variable/hanken-grotesk`) pakete gömülüdür; CSP `font-src 'self'` olduğu için dış font CDN'i kullanılmaz.

## Ekranlar

Girişten sonra rol yönlendirir: `teacher`/`admin` → `/hoca`, diğerleri → `/dersler`.

| Ekran | Yol | Durum | API |
| --- | --- | --- | --- |
| Giriş / çıkış | `/`, `/callback` | Gerçek | Keycloak Authorization Code + PKCE, `GET /api/v1/me` |
| Derslerin (öğrenci) | `/dersler` | Gerçek; tek ders varsa doğrudan açılır | `GET /api/v1/courses/enrolled` |
| Ders ana sayfası | `/ders/[id]` | **Örnek veri** | — |
| AI Tutor (Soru sor / Konu anlat / Alıştırma) | `/ders/[id]/tutor` | Gerçek AI cevabı ve gerçek kaynaklar | `GET/POST .../tutor/conversations`, `POST .../messages`, `202` gelirse `GET .../messages` ile sorgulama |
| Hocayla ders (dijital ikiz) | `/ders/[id]/hocayla-ders` | Avatar yer tutucu; konu isteği Tutor'a `?mod=explain_topic&q=` ile gider | Tutor API |
| Quiz ve sonuç | `/ders/[id]/quiz`, `.../quiz/sonuc` | **Örnek veri** | — |
| Gelişimim | `/ders/[id]/gelisim` | **Örnek veri** | — |
| Derslerim (hoca) | `/hoca` | Gerçek; ders oluşturma dahil | `GET /api/v1/courses/managed`, `POST /api/v1/courses` |
| Ders özeti (hoca) | `/hoca/[id]` | **Örnek veri** | — |
| Öğrenciler (hoca) | `/hoca/[id]/ogrenciler` | Gerçek; portal kullanıcı ID'si (UUID) ile ekleme, onaylı çıkarma | `GET/POST/DELETE .../enrollments` |

**Örnek veri** ekranlarının verisi yalnızca `lib/mocks/demo.ts`'dedir ve sayfada "Örnek veri: henüz backend'e bağlı değil" uyarısı görünür. API hatasında hiçbir ekran örnek veriye düşmez. Backend mock sağlayıcıyla çalışıyorsa (`is_mock`) cevabın üstünde "Geliştirme yanıtı, gerçek AI değil" etiketi görünür; sağlayıcı bağlı değilse (`503`) sohbet bunu açıkça söyler.

Cevaptaki `[n]` işareti `citations[n-1]` kaynağını gösterir (sözleşme §4.1). Her cevabın altında yapay zeka tarafından üretildiği yazar. Hata kodları (`401`, `403`, `404`, `429`, `502`, `503`, `504`) Türkçe mesaja çevrilir. "Tekrar dene" ağ hatası ve `503`'te aynı `client_request_id` ile, zaman aşımı ve sağlayıcı hatasında (`504`, `502`) yeni bir ID ile gönderir (sözleşme §3).

Henüz olmayanlar (backend uç noktası bekleniyor): cevaba geri bildirim, kaynak alıntı metni, kalan soru hakkı, KVKK rıza ekranı, öğrenci arama ile kayıt, hoca materyal yükleme.
