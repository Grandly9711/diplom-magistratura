#!/bin/sh
# Apply the historical base, required gate dependencies and ordered store migrations
# on the private primary already started by the calling stand. Paths are read-only.
set -eu
apply() {
    psql -XqAt -v ON_ERROR_STOP=1 -f "$1" >/dev/null
    printf 'applied %s\n' "$1" >&2
}
for f in /base/operation-store-target.postgresql.sql /base/postgres-role-bootstrap.patched-12-09-snapshot.sql \
    /base/research-logging-extension.postgresql.sql /base/migration-2026-09-22-witness-freshness.postgresql.sql \
    /base/migration-2026-09-28-witness-roles-signature-check.postgresql.sql /migrations/[0-9][0-9][0-9]_*.sql; do
    if [ "${f##*/}" = 015_executor_dispatch.sql ]; then
        apply /gate/roles.sql
        apply /gate/001_gate.sql
        apply /gate/003_executor_pep.sql
    fi
    apply "$f"
done
