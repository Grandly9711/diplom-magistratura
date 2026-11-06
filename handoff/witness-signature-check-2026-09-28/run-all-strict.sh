#!/usr/bin/env bash
# Re-run the supplied 12 Sep snapshot + Witness migrations on a disposable DB.
# Usage: DB=a_prime_test_witness PGHOST=... PGUSER=... ./run-all-strict.sh
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source_dir="${SOURCE_DIR:-$script_dir}"
if [[ ! -f "$source_dir/operation-store-target.postgresql.sql" && -z "${SOURCE_DIR:-}" ]]; then
  source_dir="$script_dir/work/witness-signature-check-2026-09-28"
fi
: "${DB:?Set DB to a disposable database name beginning with a_prime_test_}"
[[ "$DB" =~ ^a_prime_test_[a-z0-9_]+$ ]] || {
  printf 'Refusing non-disposable DB name: %s\n' "$DB" >&2
  exit 2
}
[[ -f "$source_dir/operation-store-target.postgresql.sql" ]] || {
  printf 'Missing SQL bundle in SOURCE_DIR: %s\n' "$source_dir" >&2
  exit 2
}

run_log="${RUN_LOG:-$PWD/RUN-LOG-strict.txt}"
mutant_log="${MUTANT_LOG:-$PWD/MUTANT-LOG-strict.txt}"
printf 'Test DB: %s\nSource: %s\n' "$DB" "$source_dir" | tee "$run_log"
psql -X -v ON_ERROR_STOP=1 -d postgres -Atqc 'SELECT version()' | tee -a "$run_log"

# These commands are intentionally restricted to the explicitly named disposable DB.
dropdb --if-exists -- "$DB" 2>&1 | tee -a "$run_log"
createdb -- "$DB" 2>&1 | tee -a "$run_log"

cd -- "$source_dir"
for file in \
  operation-store-target.postgresql.sql \
  postgres-role-bootstrap.patched-12-09-snapshot.sql \
  research-logging-extension.postgresql.sql \
  migration-2026-09-22-witness-freshness.postgresql.sql \
  migration-2026-09-28-witness-roles-signature-check.postgresql.sql; do
  printf '== apply %s\n' "$file" | tee -a "$run_log"
  psql -X -v ON_ERROR_STOP=1 -q -d "$DB" -f "$file" 2>&1 | tee -a "$run_log"
done

printf '== test 22.09 (Witness/freshness)\n' | tee -a "$run_log"
cat fixtures-conformance-v1-subset.sql test-2026-09-22-witness-freshness.postgresql.sql \
  | psql -X -v ON_ERROR_STOP=1 -q -d "$DB" 2>&1 | tee -a "$run_log"

printf '== test 28.09 (signature-check metadata)\n' | tee -a "$run_log"
{ cat fixtures-conformance-v1-subset.sql test-2026-09-28-signature-check.postgresql.sql; printf '\nROLLBACK;\n'; } \
  | psql -X -v ON_ERROR_STOP=1 -q -d "$DB" 2>&1 | tee -a "$run_log"

printf '== mutant: drop binding trigger; expect the precise test to fail\n' | tee -a "$run_log"
psql -X -v ON_ERROR_STOP=1 -q -d "$DB" \
  -c 'DROP TRIGGER resource_bindings_require_signature_check ON pipeline_core.resource_bindings' \
  2>&1 | tee -a "$run_log"

if { cat fixtures-conformance-v1-subset.sql test-2026-09-28-signature-check.postgresql.sql; printf '\nROLLBACK;\n'; } \
    | psql -X -v ON_ERROR_STOP=1 -q -d "$DB" >"$mutant_log" 2>&1; then
  cat "$mutant_log" >>"$run_log"
  printf 'MUTANT SURVIVED\n' | tee -a "$run_log" >&2
  exit 1
fi
cat "$mutant_log" >>"$run_log"
if ! grep -Fq 'FAIL binding_without_signature_check: statement was accepted' "$mutant_log"; then
  printf 'MUTANT FAILED FOR A DIFFERENT REASON; inspect %s\n' "$mutant_log" | tee -a "$run_log" >&2
  exit 1
fi
printf 'MUTANT KILLED by binding_without_signature_check\n' | tee -a "$run_log"
printf 'Strict run passed. Logs: %s and %s\n' "$run_log" "$mutant_log"
