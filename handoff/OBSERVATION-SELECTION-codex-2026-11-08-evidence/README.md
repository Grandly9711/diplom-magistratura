# Typed observation selection evidence — Codex, 08.11.2026

Один Codex, author implementation/self-review. Общий аудит и независимая приёмка
отложены. База `f400b29b`, реализация `9fd7d38f` + self-review fix `7d4996ac`.
[Handoff](../HANDOFF-codex-observation-selection-2026-11-08.md),
[контракт/команды](../../conformance/observationselection/README.md).

| Артефакт | Результат |
|---|---|
| `isolation-final/report.json` | 21/21 real PG/kind selection, separate production/paused driver processes, CAS/frozen-proposal races, actual lost COMMIT completion, immutable records/head; cleanup=true |
| `isolation-final/kind-report.json` | Actual cluster/roles, один runtime Create и шесть exact Witness GET, no Pods |
| `isolation-final/public/` | Public pinned Witness trust/root и exact signed response byte pairs |
| `isolation-final/postgres.txt` | Actual PG errors/queries, включая forced late head write fault |
| `root-checks/` | Docker build/vet/race/gofmt; 41 packages PASS, 1798 pass events, один Groovy runtime SKIP |
| `mutations-run1/` | 6/6 named semantic Go failures, source changes и JSON logs; compile/setup errors не принимаются |
| `verification.json` | Actual audit/source/PG fault checks, named SQL CAS/isolation mutants RED и runtime binary hashes |
| `live-run1/`, `live-run2/`, `live-run3/`, `live-final/` | Предварительные результаты: JSON parameter wiring / platform ACL errors отдельно от прошедшего run3 |
| `sources/`, `source-manifest.json` | 203 snapshots, все 198 final runtime inputs совпали с implementation commit |
| `public-key-check.json` | Пять PEM содержат только public Ed25519 SPKI, без private material |
| `cleanup.json` | Пять runtime/PG label sets, пять kind nodes, десять networks и шесть temporary directories отсутствуют |
| `packet-manifest.json` | SHA-256 каждого файла пакета, кроме самого manifest |

Proposal kind — `observed_current_absence/v1`, не terminal verdict. Новая запись
не изменяет Attempt/Operation, budget/hold и ResourceBinding. Конечный unknown
сохранён; selection + настоящий valid не обходят collection-only finalizer.
Новый round/epoch/trust может supersede metadata; будущий consumer проверяет всё
заново. Read after lost COMMIT — исторический lookup, не новый execution permit.

Actual COMMIT-loss assertion подтверждает backend completion до разрыва; Go
возвращает error без receipt, SQL lookup находит version=4. Никакого Effect retry.
Queued issuer ждёт locked selection по actual pg_blocking_pids и проходит после
COMMIT. SQL CAS mutant записывает только metadata внутри explicit ROLLBACK;
тот же named refusal oracle падает при удалённой clause и проходит после restore.

Audit GET URI точный, без cache query; статусы 200/404/404/404/404/404. Runtime
Create один, replicas=0; workload/образ/rollout не запускались. Исторический
NO_EFFECT, Create ownership, terminal classification и attestation не заявлены.
Images — cached ordinary Debian по actual IDs, без Alpine/downloads. Private
PEM, operator kubeconfig и binaries отсутствуют; public test roots включены явно.

Self-review fix: direct SQL now refuses RR/SERIALIZABLE snapshots. The same
isolation oracle fails when only that guard is removed; after restore the final
21-case profile passes. Earlier 20-case runs remain preliminary records.
