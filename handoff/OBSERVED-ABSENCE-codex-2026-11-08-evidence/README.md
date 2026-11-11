# Qualified observed-absence evidence — Codex, 08.11.2026

Один Codex, author implementation/self-review. Общий аудит и независимая приёмка
отложены. База `14cacde3`, реализация `c00d0cb3`.
[Handoff](../HANDOFF-codex-observed-absence-2026-11-08.md),
[контракт/команды](../../conformance/absencefinalization/README.md).

| Артефакт | Результат |
|---|---|
| `live-run2/report.json` | 17/17, actual signed selected absence, terminal CAS/rollback, queued issuer, three qualified completions, real lost COMMIT completion; cleanup=true |
| `live-run2/kind-report.json` | Actual roles/cluster/profile, три runtime Create 201 и шесть exact Witness 404 GET, no Pods |
| `live-run2/public/` | Public trust/root, retained public protocol requests и exact signed captured responses |
| `live-run2/postgres.txt` | Actual error/statement log, включая forced late selected-proof failure |
| `root-checks-final/` | Docker build/vet/race/gofmt, 41 packages PASS, 1815 test pass events и один Groovy runtime SKIP |
| `mutations-run1/` | 6/6 named Go semantic failures, altered sources и JSON logs; build failures не учитываются |
| `verification.json` | Exact source/audit/late-fault checks, terminal CAS RED, three distinct completions и binary hashes |
| `live-run1/`, `root-checks/` | Предварительные результаты: повторная запись write-once valid отдельно от final acceptance |
| `sources/`, `source-manifest.json` | 210 snapshots, все 205 final runtime inputs совпали с implementation commit |
| `public-key-check.json` | Два PEM содержат только Ed25519 PUBLIC KEY SPKI, без private material |
| `cleanup.json` | Два runtime/PG label sets, два kind nodes, четыре networks и три temporary directories отсутствуют |
| `packet-manifest.json` | SHA-256 каждого файла пакета, кроме самого manifest |

Qualified verifying→reconciled_absent, selected proof, journal и Operation
projection фиксируются атомарно. Late proof failure реально откатывает state,
projection, новый signature check и qualified row. SQL CAS mutant действительно
проваливает тот же named oracle; все его terminal changes затем ROLLBACK.

Production success возвращает только DB receipt. При actual backend COMMIT-loss
production process возвращает error без receipt, stable ID подтверждает committed
version=4. Use/hold/spend сохраняются, no retry/ownership/refund/attestation.
Старый raw collection API отказывает без qualification; present/forged/stale
evidence не даёт новый terminal authorization через реальное приложение.

Audit: exact Observe GET URI без resourceVersion=0, все шесть 404; runtime Create
три, по одному на independent case. Workload replicas=0, Pod/образ/rollout не
запускались. ReconciledAbsent не означает historical NO_EFFECT или trusted CI
success. Следующий attestation consumer обязан самостоятельно проверить proof.

Images cached ordinary Debian, actual IDs закреплены до запуска; no Alpine или
downloads. Public roots включены явно, private PEM/kubeconfig/binaries отсутствуют.
Historical migration sources и evidence hashes не менялись.
