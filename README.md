# Siber Güvenlik Öğrenme Portalı

FastAPI tabanlı modüler monolit prototipinin ilk kilometre taşıdır. Bu sürüm yalnızca API iskeleti, PostgreSQL bağlantısı ve temel modelleri içerir.

## Gereksinimler

- Python 3.12
- Docker Desktop (Docker Compose v2)

## Windows PowerShell ile çalıştırma

Repo kökünde:

```powershell
Copy-Item .env.example .env
docker compose -f infra/docker-compose.yml up -d
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\backend[dev]"
Set-Location backend
alembic upgrade head
uvicorn app.main:app --reload
```

API `http://127.0.0.1:8000` adresinde açılır. Sağlık uçları:

- `GET http://127.0.0.1:8000/api/v1/health`
- `GET http://127.0.0.1:8000/api/v1/health/db`
- Swagger UI: `http://127.0.0.1:8000/docs`

Testleri backend klasöründen çalıştırın:

```powershell
python -m pytest
```

Yerel veritabanını durdurmak için repo kökünden `docker compose -f infra/docker-compose.yml down` kullanın. Geliştirme verisini de silmek için `-v` ekleyin.

`.env` yerel ayarlar içindir ve Git tarafından yok sayılır. `.env.example` içindeki parola yalnızca yerel geliştirme varsayılanıdır; gerçek ortamda güçlü bir değerle değiştirin.
