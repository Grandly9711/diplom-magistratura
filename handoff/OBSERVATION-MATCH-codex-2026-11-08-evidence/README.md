# Observation matching evidence — Codex, 08.11.2026

Author implementation/self-review, один Codex. General audit/independent
acceptance deferred. База `223b616d`, реализация `b8c2f745`.
[Handoff](../HANDOFF-codex-observation-matching-2026-11-08.md) описывает границы;
[контракт/запуск](../../conformance/observationmatch/README.md) — reproducer.

| Артефакт | Результат |
|---|---|
| `live-final/report.json` | 15/15, actual signed Create/GET/body inspection, latest refusal, forged valid, drift/absence/recreate, concurrent rounds, atomicity/ACL/no Pods; cleanup=true |
| `live-final/kind-report.json` | Actual cluster/credentials/RBAC/policy и apiserver audit шести exact Witness GET / одного runtime Create |
| `live-final/public/` | Public pinned trust/root, separate runtime bootstrap, independently retained intent и captured response + signed byte pairs |
| `live-final/postgres.txt` | Actual SQL/PG diagnostics, включая forced late body INSERT error |
| `root-checks/` | Debian Docker build/vet/race/gofmt, 41 packages PASS, 1784 pass events и один Groovy runtime SKIP |
| `mutations-final/` | 10/10 named semantic failures; changed sources, commands, JSON test logs; build errors не учитываются |
| `verification.json` | Source/diagnostic/audit checks и named SQL ordering mutant RED |
| `live-run3/`, `red-issuance-deadlock.sql` | Actual pre-fix 40P01 on concurrent requests и exact defective migration |
| `live-run1/`, `live-run2/`, `live-run4/`, `mutations-run1/` | Предварительные результаты с точными source hashes, не final acceptance |
| `sources/`, `source-manifest.json` | 196 snapshots, все 191 final runtime inputs совпали с implementation revision |
| `cleanup.json` | Пять owned runtime/PG labels, пять kind nodes, десять networks и семь temporary paths отсутствуют |
| `packet-manifest.json` | SHA-256 каждого файла пакета, кроме самого manifest |

Саморевью нашло и исправило реальный lock-upgrade deadlock, воспроизведённый
двумя PostgreSQL clients. Исходная версия и лог сохранены; final NO KEY UPDATE
проходит ту же гонку. Отдельный SQL mutant DESC→ASC действительно проваливает
тот же named refusal oracle, после восстановления latest pending отказывает.
Это semantic RED; runner registry/finalizer-state ошибки ранних runs за RED
защит не засчитываются.

Witness audit: exact GET одного Deployment, без list/cache query, статусы
200/200/200/404/200/200; отдельно actual runtime Create 201 с UID, совпавшим с
первым signed body. Workload replicas=0, Pod/image pull/rollout не выполнялись.

Результат inspection — factual snapshot, не terminal proof. Fields match без
независимого expected UID остаётся unbound даже после real delete/recreate;
EffectHistory unknown. 404 не доказывает исторический NO_EFFECT. Настоящий valid
check по absence не снимает прежний collection-only finalize запрет. Snapshot
может быть superseded новым round; дальнейшая финализация требует своего CAS.

Private keys, operator kubeconfig и binaries отсутствуют. Logs содержат только
public protocol inputs/response bytes и пути к удалённым temporary files.
Все образы — cached ordinary Debian, actual IDs закреплены до запуска, без
Alpine/downloads. Historical evidence и hashes не переписывались.
