# Web uygulaması (Next.js)

Öğrencinin Keycloak ile giriş yapıp kayıtlı olduğu dersin AI tutor'una soru sorduğu sayfa.

## Çalıştırma

```sh
npm ci
npm run dev        # http://localhost:3000
npm run lint && npm run build
```

Backend (`:8000`), Keycloak (`:8080`) ve `TUTOR_PROVIDER_MODE=rag` ile açılmış API gerekir. Hepsini birlikte açmak için repo kökünde `sh scripts/demo.sh`.

| Değişken | Varsayılan | Ne işe yarar |
| --- | --- | --- |
| `PORTAL_API_URL` | `http://127.0.0.1:8000` | `/api/*` isteklerinin yönlendirildiği FastAPI adresi (sunucu tarafı) |
| `NEXT_PUBLIC_OIDC_ISSUER_URL` | `http://localhost:8080/realms/siber-portal` | Keycloak realm |
| `NEXT_PUBLIC_OIDC_CLIENT_ID` | `portal-web` | PKCE kullanan public client; tarayıcıda gizli anahtar yok |

Tarayıcı yalnızca bu uygulamanın kökenine istek atar; `next.config.ts` `/api`'yi FastAPI'ye yönlendirir, bu yüzden CORS ayarı gerekmez. Access token sekme ömrü boyunca `sessionStorage`'da tutulur ve sessizce yenilenir; sekme kapanınca oturum biter.

## Ekranlar

| Ekran | Durum | API |
| --- | --- | --- |
| Giriş / çıkış | Gerçek | Keycloak Authorization Code + PKCE |
| Ders seçimi | Gerçek | `GET /api/v1/courses/enrolled` |
| Sohbet listesi | Gerçek, sunucuda saklanır | `GET/POST /api/v1/tutor/conversations` |
| Sohbet (Soru sor / Konu anlat / Alıştırma) | Gerçek AI cevabı ve gerçek kaynaklar | `POST .../messages`, `202` gelirse `GET .../messages` ile sorgulama |

Mock ekran yok. Backend mock sağlayıcıyla çalışıyorsa cevabın üstünde "GELİŞTİRME MOCK YANITI" etiketi görünür.

Cevaptaki `[n]` işareti `citations[n-1]` kaynağını gösterir (sözleşme §4.1). Her cevabın altında yapay zeka tarafından üretildiği yazar. Hata kodları (`401`, `404`, `429`, `503`, `504`) Türkçe mesaja çevrilir; ağ hatası ya da zaman aşımında "Tekrar dene" aynı `client_request_id` ile gönderir (sözleşme §3).
