#!/bin/sh
# Classroom demo: starts DB + Keycloak, checks the models, migrates, seeds the demo accounts and
# course (test_student enrolled, unassigned sources attached), then runs the API (:8000) and the
# web app (:3000). Ctrl+C stops the API and web app; the containers keep running (stop them with
# `docker compose -f infra/docker-compose.yml stop`).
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

step "Local models (search always; answers only when the cloud cannot be reached)"
if ! curl -fs -o /dev/null http://localhost:11434/api/version; then
  echo "Ollama is not running: brew services start ollama"; exit 1
fi
for model in $(env_value EMBEDDING_MODEL) $(env_value LLM_FALLBACK_MODELS | tr -d '[]"' | tr ',' ' '); do
  case "$model" in
    ollama/* | ollama_chat/*) name=${model#*/}; ollama list | grep -q "^$name" || ollama pull "$name" ;;
  esac
done
[ -n "$(env_value LLM_API_KEY)" ] || echo "LLM_API_KEY is empty: answers will come from the slower local model."
# Loading the search model takes 10 s or more; do it now rather than on the first question.
embedding_name=$(env_value EMBEDDING_MODEL)
curl -fs -o /dev/null http://localhost:11434/api/embed \
  -d "{\"model\":\"${embedding_name#*/}\",\"input\":\"hazırlık\"}" || echo "Could not warm up the search model."

step "Migrations, demo accounts and demo course"
(cd backend && .venv/bin/alembic upgrade head)
sh infra/keycloak/seed-demo-users.sh
# A Keycloak user's id is the token's sub; the portal links profiles and enrollments to it.
# The admin password comes from the container's own environment, never from argv.
sub_of() {
  sub=$(docker exec -e "DEMO_LOOKUP=$1" siber-portal-keycloak sh -c '
    export KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD"
    KC=/opt/keycloak/bin/kcadm.sh; CONFIG=/tmp/kcadm-demo.config
    "$KC" config credentials --config "$CONFIG" --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null 2>&1
    "$KC" get users --config "$CONFIG" -r siber-portal -q exact=true -q "username=$DEMO_LOOKUP" \
      --fields id --format csv --noquotes
    rm -f "$CONFIG"')
  [ -n "$sub" ] || { echo "Keycloak user $1 not found; did seed-demo-users.sh fail?" >&2; exit 1; }
  echo "$sub"
}
STUDENT_SUB=$(sub_of test_student)
TEACHER_SUB=$(sub_of test_teacher)
(cd backend && .venv/bin/python scripts/seed_demo_course.py \
  --student-sub "$STUDENT_SUB" --teacher-sub "$TEACHER_SUB" --attach-unassigned)

step "API and web app"
[ -d frontend/node_modules ] || (cd frontend && npm ci) >"$LOGS/npm.log" 2>&1
(cd frontend && npm run build) >"$LOGS/web-build.log" 2>&1
# RAG answers. The LLM budget (140 s) leaves room for the local fallback model (30-90 s on
# 8 GB RAM) and stays inside the tutor API's provider timeout (150 s).
(cd backend && TUTOR_PROVIDER_MODE=rag TUTOR_PROVIDER_TIMEOUT_SECONDS=150 LLM_TOTAL_TIMEOUT_SECONDS=140 \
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
echo "Ready: http://localhost:3000   (test_student / test_teacher, password = DEMO_USER_PASSWORD in .env)"
echo "Logs: $LOGS/   Stop: Ctrl+C"
command -v open >/dev/null && open http://localhost:3000
wait
