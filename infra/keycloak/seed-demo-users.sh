#!/bin/sh
# Creates the classroom demo accounts in the running Keycloak (idempotent) and repairs the
# portal-web audience mapper on realms imported before that fix.
#   ogrenci1 -> role student, hoca -> role teacher
# Usage (repo root): sh infra/keycloak/seed-demo-users.sh
# Reads KC_BOOTSTRAP_ADMIN_USERNAME/PASSWORD and DEMO_USER_PASSWORD from .env.
set -eu
env_value() { sed -n "s/^$1=//p" .env | tail -n 1; }  # .env is not shell syntax, so no sourcing
KC_BOOTSTRAP_ADMIN_USERNAME=$(env_value KC_BOOTSTRAP_ADMIN_USERNAME)
KC_BOOTSTRAP_ADMIN_PASSWORD=$(env_value KC_BOOTSTRAP_ADMIN_PASSWORD)
DEMO_USER_PASSWORD=$(env_value DEMO_USER_PASSWORD)
: "${DEMO_USER_PASSWORD:?Set DEMO_USER_PASSWORD in .env}"
KC="docker exec siber-portal-keycloak /opt/keycloak/bin/kcadm.sh"
# Secrets go through stdin into KC_CLI_PASSWORD (read by kcadm), never through argv, so
# they do not show up in `ps` on the host or in the container. printf is a shell builtin.
kc_secret() {
  secret=$1; shift
  printf '%s\n' "$secret" | docker exec -i siber-portal-keycloak sh -c \
    'IFS= read -r KC_CLI_PASSWORD; export KC_CLI_PASSWORD; exec /opt/keycloak/bin/kcadm.sh "$@"' kcadm "$@"
}

kc_secret "$KC_BOOTSTRAP_ADMIN_PASSWORD" config credentials --server http://localhost:8080 \
  --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null

# Realms imported before brute-force protection was added to the realm JSON.
$KC update realms/siber-portal -s bruteForceProtected=true -s failureFactor=10 \
  -s waitIncrementSeconds=60 -s maxFailureWaitSeconds=900

# Realms imported before the audience-mapper fix lack aud=portal-api (every API call 401s).
web_id=$($KC get clients -r siber-portal -q clientId=portal-web --fields id --format csv --noquotes)
for mapper in $($KC get "clients/$web_id/protocol-mappers/models" -r siber-portal --fields id,protocolMapper --format csv --noquotes | sed -n 's/,oidc-audience-mapper$//p'); do
  $KC update "clients/$web_id/protocol-mappers/models/$mapper" -r siber-portal -s 'config."access.token.claim"=true'
done

seed() {
  username=$1 role=$2 first=$3
  if [ -z "$($KC get users -r siber-portal -q exact=true -q username="$username" --fields id --format csv --noquotes)" ]; then
    $KC create users -r siber-portal -s username="$username" -s enabled=true \
      -s firstName="$first" -s lastName="Demo" -s email="$username@demo.local" -s emailVerified=true >/dev/null
  fi
  kc_secret "$DEMO_USER_PASSWORD" set-password -r siber-portal --username "$username"
  $KC add-roles -r siber-portal --uusername "$username" --rolename "$role"
  echo "ready: $username ($role)"
}

seed ogrenci1 student Ogrenci
seed hoca teacher Hoca
