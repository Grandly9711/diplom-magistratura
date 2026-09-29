#!/usr/bin/env bash
# Дополнительные мутанты ревизии 2. Каждый ломает одно правило; тест обязан упасть по своей причине.
# Использование: DB=a_prime_test_witness PGHOST=... PGUSER=... ./run-mutants.sh (после run-all-strict.sh)
set -euo pipefail
cd "$(dirname "$0")"
: "${DB:?}"; [[ "$DB" =~ ^a_prime_test_[a-z0-9_]+$ ]] || { echo "refusing $DB" >&2; exit 2; }
run_suite() { { cat fixtures-conformance-v1-subset.sql test-2026-09-28-signature-check.postgresql.sql; printf '\nROLLBACK;\n'; } \
  | psql -X -v ON_ERROR_STOP=1 -q -d "$DB" >"$1" 2>&1; }
check_mutant() { # name, sql-file-that-breaks-one-rule, expected-failing-test
  # Мутант применяется к одноразовой БД и не откатывается: после скрипта БД пересоздать.
  local name=$1 sql=$2 expect=$3 log="MUTANT-$1.txt"
  psql -X -v ON_ERROR_STOP=1 -q -d "$DB" -f "$sql" >/dev/null
  if run_suite "$log"; then echo "MUTANT $name SURVIVED"; exit 1; fi
  grep -Fq "FAIL $expect" "$log" || { echo "MUTANT $name failed for another reason, see $log"; exit 1; }
  echo "MUTANT $name KILLED by $expect"
}
# Восстановить схему после мутанта из run-all-strict.sh
psql -X -v ON_ERROR_STOP=1 -q -d "$DB" -c "CREATE TRIGGER resource_bindings_require_signature_check BEFORE INSERT OR UPDATE ON pipeline_core.resource_bindings FOR EACH ROW EXECUTE FUNCTION pipeline_core.require_signature_checked_evidence()"
run_suite MUTANT-baseline.txt || { echo "baseline broken"; exit 1; }
check_mutant no_quarantine_on_revocation mutant-no-quarantine.sql revocation_quarantines_dependent_bindings
check_mutant invalid_not_permanent mutant-invalid-not-permanent.sql invalid_is_permanent_across_rotation
echo "ALL EXTRA MUTANTS KILLED"
