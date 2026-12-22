#!/bin/sh
# Apply the repository's historical base and migrations to a private PostgreSQL.
# Role checks use distinct socket logins. Neither a deployment nor a DB endpoint is an input.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P)
image=postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
docker run --rm --init --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user postgres --label aprime.fixture=store-read-access \
    --mount "type=bind,src=$root/handoff/witness-signature-check-2026-09-28,dst=/base,readonly" \
    --mount "type=bind,src=$root/sql/operationstore,dst=/migrations,readonly" \
    --mount "type=bind,src=$root/sql/dispatchgate,dst=/gate,readonly" \
    --mount "type=bind,src=$root/conformance/gitopshealth/testdata/store-access.sql,dst=/check.sql,readonly" \
    --mount "type=bind,src=$root/conformance/gitopshealth/testdata/install-store.sh,dst=/install-store.sh,readonly" \
    --tmpfs /tmp:rw,nosuid,nodev,mode=1777 --tmpfs /var/lib/postgresql:rw,nosuid,nodev \
    --entrypoint /bin/sh "$image" -eu -c '
    export PGHOST=/tmp PGUSER=postgres PGDATABASE=postgres LC_ALL=C
    initdb -D /tmp/db --auth-local=trust --auth-host=reject --no-locale --encoding=UTF8 >/dev/null
    pg_ctl -D /tmp/db -o "-c listen_addresses= -k /tmp" -l /tmp/server.log -w start >/dev/null
    trap "pg_ctl -D /tmp/db -m fast -w stop >/dev/null" EXIT
    export PGOPTIONS="-c client_min_messages=warning -c statement_timeout=30000"
    sh /install-store.sh
    psql -XqAt -v ON_ERROR_STOP=1 -f /check.sql'
