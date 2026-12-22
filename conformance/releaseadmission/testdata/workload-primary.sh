#!/bin/sh
# All private state, the local mTLS listener and keys live in this container's tmpfs.
set -eu
umask 077
mkdir -p /tmp/identity
cd /tmp/identity
openssl req -new -x509 -newkey ed25519 -nodes -keyout ca.key -out ca.pem -days 1 -subj /CN=fixture-root \
    -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign,cRLSign
for role in database fixture_authorizer fixture_authorizer_b fixture_draft fixture_intake fixture_legacy fixture_foreign fixture_guard fixture_executor fixture_retain fixture_retain_slow fixture_obs_witness fixture_obs_controller; do
    usage=clientAuth
    [ "$role" != database ] || usage=serverAuth
    openssl req -new -newkey ed25519 -nodes -keyout "$role.key" -out "$role.csr" -subj "/CN=$role"
    printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=%s\nsubjectAltName=DNS:db.fixture.test\n' "$usage" > ext
    openssl x509 -req -in "$role.csr" -CA ca.pem -CAkey ca.key -out "$role.pem" -days 1 -extfile ext
done
openssl genpkey -algorithm ed25519 -out issuer.key
initdb -D /tmp/db --auth-local=trust --auth-host=reject --no-locale --encoding=UTF8 >/dev/null
cat >> /tmp/db/postgresql.conf <<'PG'
listen_addresses='127.0.0.1'
unix_socket_directories='/tmp'
unix_socket_permissions=0700
ssl=on
ssl_min_protocol_version='TLSv1.3'
ssl_ca_file='/tmp/identity/ca.pem'
ssl_cert_file='/tmp/identity/database.pem'
ssl_key_file='/tmp/identity/database.key'
PG
cat > /tmp/db/pg_hba.conf <<'HBA'
local all all trust
hostssl postgres fixture_authorizer,fixture_authorizer_b,fixture_draft,fixture_intake,fixture_legacy,fixture_foreign,fixture_guard,fixture_executor,fixture_retain,fixture_retain_slow,fixture_obs_witness,fixture_obs_controller 127.0.0.1/32 cert
HBA
pg_ctl -D /tmp/db -l /tmp/postgres.log -w -t 20 start
PGHOST=/tmp PGUSER=postgres PGDATABASE=postgres PGOPTIONS='-c client_min_messages=warning' sh /install-store.sh
