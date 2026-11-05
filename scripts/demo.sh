#!/bin/sh
# Classroom demo: starts DB + Keycloak, checks the models, migrates, seeds demo users and
# the demo course (ogrenci1 enrolled, ingested sources attached),
# then runs the API (:8000) and the web app (:3000). Ctrl+C stops the API and web app;
# the containers keep running (stop them with `docker compose -f infra/docker-compose.yml stop`).
#
# Usage (repo root):  sh scripts/demo.sh
# Never use `docker compose down -v`: it deletes the portal database and ingested sources.
set -eu
cd "$(dirname "$0")/.."
LOGS=.demo-logs
mkdir -p "$LOGS"

step() { printf '\n==> %s\n' "$1"; }
env_value() { sed -n "s/^$1=//p" .env | tail -n 1; }
wait_for() { # url, name, tries
  i=0
  until curl -fs -o /dev/null "$1"; do
    i=$((i + 1))
    [ "$i" -ge "$3" ] && { echo "$2 did not start; see $LOGS/"; exit 1; }
    sleep 2
  done
}

[ -f .env ] || { echo ".env missing: cp .env.example .env and fill it in"; exit 1; }
[ -x backend/.venv/bin/python ] || {
  echo "backend/.venv missing: cd backend && python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'"
  exit 1
}
command -v npm >/dev/null || { echo "Node.js (>= 20.9) and npm are required for the web app"; exit 1; }

step "Database and Keycloak"
COMPOSE="docker compose -f infra/docker-compose.yml --env-file .env"
# If another Postgres already owns 5432, publish the portal DB on the port DATABASE_URL names.
DB_PORT=$(env_value DATABASE_URL | sed -n 's#.*@[^:/]*:\([0-9]*\)/.*#\1#p')
if [ -n "$DB_PORT" ] && [ "$DB_PORT" != 5432 ]; then
  printf 'services:\n  db:\n    ports: !override\n      - "127.0.0.1:%s:5432"\n' "$DB_PORT" > "$LOGS/compose.port.yml"
  COMPOSE="$COMPOSE -f $LOGS/compose.port.yml"
fi
$COMPOSE up -d db keycloak
wait_for "http://localhost:8080/realms/siber-portal/.well-known/openid-configuration" Keycloak 90

step "Local models (search always; answers only as fallback)"
if ! curl -fs -o /dev/null http://localhost:11434/api/version; then
  echo "Ollama is not running: brew services start ollama"; exit 1
fi
for model in $(env_value EMBEDDING_MODEL) $(env_value LLM_FALLBACK_MODELS | tr -d '[]"' | tr ',' ' '); do
  case "$model" in
    ollama/* | ollama_chat/*) name=${model#*/}; ollama list | grep -q "^$name" || ollama pull "$name" ;;
  esac
done
[ -n "$(env_value LLM_API_KEY)" ] || echo "LLM_API_KEY is empty: answers will come from the slower local model."

step "Migrations, demo users and demo course"
(cd backend && .venv/bin/alembic upgrade head)
sh infra/keycloak/seed-demo-users.sh
# A Keycloak user's id is the token's sub; the portal links profiles and enrollments to it.
KC="docker exec siber-portal-keycloak /opt/keycloak/bin/kcadm.sh"
sub_of() {
  sub=$($KC get users -r siber-portal -q exact=true -q username="$1" --fields id --format csv --noquotes)
  [ -n "$sub" ] || { echo "Keycloak user $1 not found; did seed-demo-users.sh fail?" >&2; exit 1; }
  echo "$sub"
}
STUDENT_SUB=$(sub_of ogrenci1)
TEACHER_SUB=$(sub_of hoca)
(cd backend && .venv/bin/python scripts/seed_demo_course.py \
  --student-sub "$STUDENT_SUB" --teacher-sub "$TEACHER_SUB")

step "API and web app"
[ -d frontend/node_modules ] || (cd frontend && npm ci) >"$LOGS/npm.log" 2>&1
(cd frontend && npm run build) >"$LOGS/web-build.log" 2>&1
# Voice (digital twin, generic Turkish voice) only when its local models are installed.
VOICE_ENV="VOICE_STT_PROVIDER=none VOICE_TTS_PROVIDER=none"
if [ -f backend/models/piper/tr_TR-dfki-medium.onnx ] && backend/.venv/bin/python -c "import faster_whisper, piper" 2>/dev/null; then
  VOICE_ENV="VOICE_STT_PROVIDER=faster-whisper VOICE_TTS_PROVIDER=piper"
  echo "Voice: on (generic Turkish voice, not the professor's)"
else
  echo "Voice: off (cd backend && pip install -e '.[voice]', then download the Piper voice; see README)"
fi
# RAG answers. The LLM budget (140 s) leaves room for the local fallback model (30-90 s on
# 8 GB RAM) and stays inside the tutor API's provider timeout (150 s).
(cd backend && env $VOICE_ENV TUTOR_PROVIDER_MODE=rag TUTOR_PROVIDER_TIMEOUT_SECONDS=150 LLM_TOTAL_TIMEOUT_SECONDS=140 \
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) >"$LOGS/api.log" 2>&1 &
API_PID=$!
(cd frontend && exec npm run start -- --port 3000) >"$LOGS/web.log" 2>&1 &
WEB_PID=$!
stop() { kill $API_PID $WEB_PID 2>/dev/null || true; }
trap 'stop; trap - EXIT; echo; echo stopped; exit 130' INT TERM
trap stop EXIT
wait_for http://127.0.0.1:8000/api/v1/health API 30
wait_for http://localhost:3000 "Web app" 30

echo
echo "Ready: http://localhost:3000   (ogrenci1 / hoca, password = DEMO_USER_PASSWORD in .env)"
echo "Logs: $LOGS/   Stop: Ctrl+C"
command -v open >/dev/null && open http://localhost:3000
wait
