#!/bin/sh
# Classroom demo in an isolated environment: its own Compose project, database volume, Keycloak
# database and loopback ports, all named in .env.demo (docs/demo-isolation.md). The developer's
# PostgreSQL, Keycloak and .env are never used.
#
# Order: preflight plan -> isolated compose up -> verify -> guarded migrate -> demo accounts ->
# demo course (+ optional source PDF) -> API and web app. Ctrl+C stops the API and web app; the
# demo containers keep running until `docker compose --project-name <project> ... stop`.
#
# Usage (repo root):  sh scripts/demo.sh
#                     DEMO_SOURCE_PDF=/path/book.pdf DEMO_SOURCE_TITLE="Kitap" sh scripts/demo.sh
# Never use `docker compose down -v`: it deletes the demo database and its ingested sources.
set -eu
cd "$(dirname "$0")/.."
ENV_FILE=.env.demo
LOGS=.demo-logs
PY=backend/.venv/bin/python

step() { printf '\n==> %s\n' "$1"; }
env_value() { sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1; }
with_env() { profile=$1; shift; "$PY" backend/scripts/demo_env.py --profile "$profile" -- "$@"; }
wait_for() { # url, name, tries
  i=0
  until curl -fs -o /dev/null "$1"; do
    i=$((i + 1))
    [ "$i" -ge "$3" ] && { echo "$2 did not start; see $LOGS/"; exit 1; }
    sleep 2
  done
}

[ -f "$ENV_FILE" ] || { echo "$ENV_FILE missing: cp demo.env.example .env.demo and replace every placeholder"; exit 1; }
[ -x "$PY" ] || {
  echo "backend/.venv missing: cd backend && python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'"
  exit 1
}
step "Preflight: isolated project, demo-only names, free loopback ports"
"$PY" backend/scripts/demo_preflight.py plan --env-file "$ENV_FILE"

# The plan validated the explicit project name before it is used by any Compose command.
PROJECT=$(env_value DEMO_COMPOSE_PROJECT)
compose() {
  docker compose --project-name "$PROJECT" --env-file "$ENV_FILE" \
    -f infra/docker-compose.yml -f infra/docker-compose.demo.yml "$@"
}
command -v npm >/dev/null || { echo "Node.js (>= 20.9) and npm are required for the web app"; exit 1; }

# No filesystem or Compose side effects occur until the explicit demo target passes plan.
mkdir -p "$LOGS"

step "Demo database and Keycloak"
compose up -d db keycloak
ISSUER=$(env_value OIDC_ISSUER_URL)
wait_for "$ISSUER/.well-known/openid-configuration" Keycloak 120
"$PY" backend/scripts/demo_preflight.py verify --env-file "$ENV_FILE"
"$PY" backend/scripts/demo_preflight.py migrate --env-file "$ENV_FILE"

step "Local models (search always; answers only when the cloud cannot be reached)"
if ! curl -fs -o /dev/null http://localhost:11434/api/version; then
  echo "Ollama is not running: brew services start ollama"; exit 1
fi
for model in $(env_value EMBEDDING_MODEL) $(env_value LLM_FALLBACK_MODELS | tr -d '[]"' | tr ',' ' '); do
  case "$model" in
    ollama/* | ollama_chat/*) name=${model#*/}; ollama list | grep -q "^$name" || ollama pull "$name" ;;
  esac
done
case "$(env_value LLM_API_KEY)" in
  "" | replace_with*) echo "LLM_API_KEY is not set in $ENV_FILE: answers will come from the slower local model." ;;
esac
# Loading the search model takes 10 s or more; do it now rather than on the first question.
embedding_name=$(env_value EMBEDDING_MODEL)
curl -fs -o /dev/null http://localhost:11434/api/embed \
  -d "{\"model\":\"${embedding_name#*/}\",\"input\":\"hazırlık\"}" || echo "Could not warm up the search model."

step "Demo accounts and demo course"
with_env keycloak sh infra/keycloak/seed-demo-users.sh
KEYCLOAK_CONTAINER=$(compose ps -q keycloak)
[ -n "$KEYCLOAK_CONTAINER" ] || { echo "The demo Keycloak container is not running."; exit 1; }
# A Keycloak user's id is the token's sub; the portal links profiles and enrollments to it.
# The admin password comes from the container's own environment, never from argv, and the
# temporary kcadm config is removed even if the lookup is interrupted.
sub_of() {
  sub=$(docker exec -e "DEMO_LOOKUP=$1" "$KEYCLOAK_CONTAINER" sh -c '
    CONFIG=/tmp/kcadm-demo-$$.config
    trap "rm -f \"$CONFIG\"" EXIT INT TERM
    export KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD"
    KC=/opt/keycloak/bin/kcadm.sh
    "$KC" config credentials --config "$CONFIG" --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null 2>&1
    "$KC" get users --config "$CONFIG" -r siber-portal -q exact=true -q "username=$DEMO_LOOKUP" \
      --fields id --format csv --noquotes')
  [ -n "$sub" ] || { echo "Keycloak user $1 not found; did seed-demo-users.sh fail?" >&2; exit 1; }
  echo "$sub"
}
STUDENT_SUB=$(sub_of test_student)
TEACHER_SUB=$(sub_of test_teacher)
SEED_OUTPUT=$(with_env python "$PY" backend/scripts/seed_demo_course.py \
  --student-sub "$STUDENT_SUB" --teacher-sub "$TEACHER_SUB")
echo "$SEED_OUTPUT"
COURSE_ID=$(echo "$SEED_OUTPUT" | sed -n 's/^course_id=//p')
if [ -n "${DEMO_SOURCE_PDF:-}" ]; then
  # Only the source named here is attached; re-running with the same file does nothing.
  with_env python "$PY" backend/scripts/ingest_pdf.py "$DEMO_SOURCE_PDF" \
    --title "${DEMO_SOURCE_TITLE:-$(basename "$DEMO_SOURCE_PDF" .pdf)}" --course-id "$COURSE_ID"
fi

step "API and web app"
API_PORT=$(env_value DEMO_API_PORT)
WEB_PORT=$(env_value DEMO_WEB_PORT)
[ -d frontend/node_modules ] || (cd frontend && npm ci) >"$LOGS/npm.log" 2>&1
# NEXT_PUBLIC_* values are compiled into the bundle, so the build gets the demo issuer.
(cd frontend && "../$PY" ../backend/scripts/demo_env.py --profile web -- npm run build) >"$LOGS/web-build.log" 2>&1
(cd backend && exec .venv/bin/python scripts/demo_env.py --profile python -- \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT") >"$LOGS/api.log" 2>&1 &
API_PID=$!
(cd frontend && exec "../$PY" ../backend/scripts/demo_env.py --profile web -- \
  npm run start -- --port "$WEB_PORT") >"$LOGS/web.log" 2>&1 &
WEB_PID=$!
stop() { kill $API_PID $WEB_PID 2>/dev/null || true; }
trap 'stop; trap - EXIT; echo; echo stopped; exit 130' INT TERM
trap stop EXIT
wait_for "http://127.0.0.1:$API_PORT/api/v1/health" API 30
wait_for "http://localhost:$WEB_PORT" "Web app" 30

echo
echo "Ready: http://localhost:$WEB_PORT   (test_student / test_teacher, password = DEMO_USER_PASSWORD in $ENV_FILE)"
echo "Logs: $LOGS/   Stop: Ctrl+C   Containers: docker compose --project-name $PROJECT --env-file $ENV_FILE -f infra/docker-compose.yml -f infra/docker-compose.demo.yml stop"
command -v open >/dev/null && open "http://localhost:$WEB_PORT"
wait
