# İzole sınıf demosu ortamı

Bu taslak, PR #32'nin demo akışını geliştirme PostgreSQL ve Keycloak kaynaklarından
ayırır. `scripts/demo.sh` henüz bu arayüze bağlanmadı; entegrasyon Developer A ile
koordinasyon gerektirir.

## Kaynaklar

- `.env.demo`, `demo.env.example` dosyasından kopyalanır. `.env.*` Git tarafından
  yok sayılır. Gerçek parolalar yalnız bu yerel dosyaya konur; şablondaki tüm
  `replace_with_...` değerleri değiştirilir.
- `DEMO_COMPOSE_PROJECT`, `siber-demo-<owner>-<8-hex-suffix>` biçiminde benzersiz
  olmalıdır. Bu isim container, network ve `*_postgres_data` volume etiketlerinde
  doğrulanır.
- PostgreSQL uygulama DB'si `portal_demo`; Keycloak kendi aynı PostgreSQL
  cluster'ındaki ayrı `keycloak_demo` DB'sini kullanır. İki kullanıcı/DB adı
  ayrıdır. Volume adı açıkça proje adına bağlanır ve `external` değildir.
- PostgreSQL `127.0.0.1:55432`, Keycloak `127.0.0.1:8180` üzerinden yayınlanır.
  API `8000`, Next.js `3000` portları başlamadan önce boş olmalıdır. Herhangi bir
  port doluysa preflight durur.
- Keycloak issuer `http://127.0.0.1:8180/realms/siber-portal` olmalıdır. Realm'in
  verisi yalnız izole Keycloak container'ının bağlandığı `keycloak_demo` DB'sindedir.
- Demo uygulama `DATABASE_URL` ile `DEMO_DATABASE_URL` değerlerinin aynı olmasını
  ister; yalnız loopback ve tanımlı demo portuna izin verir. Veritabanı adının
  `portal_demo*` ve Keycloak DB'sinin `keycloak_demo*` olması tek başına yeterli
  sayılmaz: canlı DB bağlantısındaki PostgreSQL cluster kimliği Compose DB
  container'ından içeride alınan kimlikle eşleştirilir.

## A'nın `scripts/demo.sh` entegrasyon arayüzü

1. Demo ortamını hazırla ve sadece yapılandırmayı doğrula:

   ```sh
   python backend/scripts/demo_preflight.py plan --env-file .env.demo
   ```

2. Compose proje adını secretsız biçimde oku ve yalnız izole dosyalarla servisleri
   başlat. `infra/docker-compose.demo.yml`, sabit `container_name` alanlarını
   sıfırlar, host portlarını loopback'e taşır ve proje-özel PostgreSQL volume'u
   kullanır:

   ```sh
   PROJECT=$(python -c "from dotenv import dotenv_values; print(dotenv_values('.env.demo')['DEMO_COMPOSE_PROJECT'])")
   docker compose --project-name "$PROJECT" --env-file .env.demo \
     -f infra/docker-compose.yml -f infra/docker-compose.demo.yml up -d db keycloak
   ```

3. Keycloak hazır olduktan sonra canlı container etiketleri, gerçek DB cluster
   kimliği ve OIDC issuer'ı doğrula; ardından migration'ı yalnız bu doğrulanmış
   hedefte çalıştır:

   ```sh
   python backend/scripts/demo_preflight.py verify --env-file .env.demo
   python backend/scripts/demo_preflight.py migrate --env-file .env.demo
   ```

   `migrate`, `alembic upgrade head` dışında migration komutu çalıştırmaz. `stamp`,
   downgrade, volume silme veya Compose cleanup yapmaz. Yanlış hedefte doğrulama
   başarısız olursa migration çağrılmaz.

4. Demo kullanıcı seeder'ı yalnız doğrulanmış izole issuer'a karşı çalıştırılmalı.
   Mevcut hesabı resetlememe/rol değiştirmeme garantisi A'nın seeder sözleşmesinde
   kalır. Seeder başarısız olursa gizli içerik veya token içeren geçici dosya
   bırakmadığı A tarafından ayrıca doğrulanmalıdır.

5. Backend ve web süreçlerine `.env.demo`'daki gerekli değişkenler verilmeli;
   frontend sürecine Keycloak admin, DB veya demo kullanıcı parolaları aktarılmamalı.
   Browser callback'in `localhost` veya `127.0.0.1:3000` biçimi realm client'ta
   mevcut exact redirect URI'lerden biriyle eşleşmelidir.

## Sınırlar

Bu PR demo seed kodunu veya `scripts/demo.sh` dosyasını değiştirmez. A'nın script'i
bu preflight'i çağırana kadar mevcut demo akışı korumalı değildir ve çalıştırılmamalıdır.
İzole Compose kaynaklarının canlı başlatma/teardown testi henüz yapılmamıştır.
