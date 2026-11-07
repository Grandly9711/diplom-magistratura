# Executor policy evidence — Codex, 08.11.2026

Author implementation/self-review, один Codex, общий аудит отложен. База
`e0a36774`, реализация `492ff72c`. Старые evidence не менялись.
[Handoff](../HANDOFF-codex-executor-policy-2026-11-08.md) содержит точные границы;
[README профиля](../../conformance/executorpolicy/README.md) — команды запуска.

| Артефакт | Наблюдение |
|---|---|
| `live-final/report.json` | 7/7 real PG + mTLS, signed post-TLS revocation, separate-process rollback refusal, pre-marker denials; cleanup=true |
| `live-final/public/` | Public bootstrap/request/capsule и initial heads; private keys не включены |
| `kind-final/report.json` | 5/5, actual GET objects/UID, runtime audit 201/409/403, SQL states, signed capsules и durable heads; cleanup=true |
| `kind-final/kind-report.json` | Actual server/registration, RBAC/CEL probes, named pre-policy RED, all user audit events; cleaned=true |
| `mutations-run2/` | 9/9 named semantic failures, exact changed sources и Go JSON logs; build failures не принимаются |
| `root-checks-final/` | Полные Docker commands/results: build/vet/race/gofmt; 40 Go packages PASS, один Groovy SKIP |
| `live-run1/`, `kind-run1/`, `mutations-run1/`, `root-checks/` | Предварительные результаты, не final acceptance |
| `sources/`, `source-manifest.json` | 184 implementation-revision-pinned snapshots, все 182 final kind inputs совпали |
| `source-variants/live-final-check.py` | Точная версия live runner до усиления kind assertions/report collection; SHA-256 совпал с live report |
| `cleanup.json` | Отсутствие owned PG/runtime labels, kind nodes, networks и временных путей проверено отдельно |
| `packet-manifest.json` | Хэши всех файлов пакета, кроме самого manifest |

Final live/kind binary одинаков:
`sha256:234885726f757b398ee655966c3a98b655751237d3bd0358e35f24fc54b01d52`.
Public capsule/root и точные source hashes позволяют проверить связь с кодом;
это авторский evidence packet, не независимая подпись/приёмка. JSON payload hashes
относятся к exact bytes, не к JCS или upstream SecureWorkload canonicalization.

Actual Deployment имеет replicas=0, workload/образ не запускались, rollout не
проверялся. Fixture Observe GET не является signed ObservationWitness proof.
HTTP 201/409/403 остаются transport metadata; PG Operation остаётся indeterminate,
с conservative charges/holds и запретом второго send. Signed policy — offline
lease <=120s, без мгновенного online revocation и full-filesystem restore fence.
Publisher/enrollment/qualification/initial checkpoint — доверенные upstream
предпосылки. Witness matching/FW-03/FW-04 и outcome classification остаются OPEN.

Нет private PEM/keys/operator kubeconfig или runtime binaries. Logs содержат
пути к удалённым временным credentials, public inputs, SQL и audit metadata.
Cached Debian images использованы по actual IDs с --pull=never; no Alpine.
Новых инструментов/образов не скачивали; kind/kubectl из /tmp остаются tool cache.
