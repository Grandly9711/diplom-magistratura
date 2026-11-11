# Executor Create / kind evidence — Codex, 07.11.2026

Один автор, реализация и саморевью. Общий аудит и независимая приёмка отложены
владельцем. База `4a5b5a79`, conformance срез `ff89a0cf`. Runtime Go, SQL и
dependency versions сохранены; прежние evidence не изменялись.

[Контракт и команды](../../conformance/executorkind/README.md),
[handoff и ограничения](../HANDOFF-codex-executor-kind-2026-11-07.md).

| Артефакт | Наблюдение |
|---|---|
| `tool-downloads.json` | Official kind/kubectl URLs, curl statuses и совпавшие опубликованные SHA-256; инструменты только в /tmp |
| `live-run1/report.json` | 9/9 на реальном kind, cleanup=true; предварительный raw admission RED |
| `live-run1/kind-report.json` | Actual API version, registration, raw RBAC/policy probes и audit |
| `live-run2/report.json` | Итоговые 9/9, actual PG state/SQL sessions, separate Go processes, source hashes, observations, три runtime audit events; cleanup=true |
| `live-run2/kind-report.json` | Actual internal/IPAM/node OS, completed CSR/credential/RBAC/profile, named ScopeViolation RED и все user audit events |
| `scope-red.json` | Именованный semantic RED до установки policy, потом точные четыре GREEN policy refusals |
| `sources/`, `source-manifest.json` | Exact source snapshots, sourceDigests совпадают с run2 и implementation commit |
| `cleanup.json` | Read-only финальные проверки отсутствия owned kind/PG containers и сетей |
| `packet-manifest.json` | Хэши всех файлов нового пакета, кроме самого manifest |

Финальные инварианты: настоящий Create 201 с actor `aprime-create-executor`,
реальный UID/owner/image/managedFields и отдельный exact Observe GET; никакого
второго request/debit при replay; Create 409 после конкурирующего foreign Create
сохраняет чужой UID/owner/image; Create 403 после RBAC revoke не повторяется.
Три actual runtime audit requests имеют одну collection URI с fieldManager и
статусы **201,409,403**, без update/patch/SSA fallback. Raw test probes имеют
отдельный User-Agent и не объявляются защищёнными dispatches.

Отдельные контроли: 15 actual RBAC 403, четыре policy 403 с ожидаемыми конкретными
messages, valid dry-run Create 201 и allowed exact Observe 404. Перед установкой
policy RBAC допускает foreign-name dry-run Create 201, и тот же refusal oracle
выбрасывает `scope-create-refusal-missing`. Это пойманный semantic RED, а не
overall failed run; dry-run не сохраняет объект. В run1 был raw mismatch record,
в run2 действительно вызван named oracle. Compilation/setup error за RED не
принимается.

`observations` — реальные TLS-authenticated fixture GET, **не signed Witness
evidence**. Audit requestObject defaulted; он не является exact request bytes.
Полные input JSON bytes/DSSE и реальные PG receipts сохранены отдельно.
Персистентный workload имеет **replicas=0**. Pod/образ не запускались и rollout
не проверялся. Operation остаётся `indeterminate`, без ResourceBinding или
terminal/outcome attestation; HTTP 201 не подменяет их.

Квалификация — operator-created static scope policy для этого mutator CN:
target/owner/image/container/zero replicas. Она не является production manifest
security policy, release verifier или signed current policy loader. Negative pin
case намеренно меняет owner-protected registration в disposable child database;
runtime такого права не получает. Context intake удерживается независимо от
frozen record. Signer private keys, CA private key и operator/Observe credentials
не попадают в Executor mounts.

Go binaries собраны в cached ordinary Debian Docker, exact modules без сети.
Kubernetes 1.37.0 / kind 0.33.0, server Go 1.26.6, runtime Go 1.27.3,
PG 18.6, OpenSSL 3.5.7; image IDs, node digest и tool hashes в reports.
Known external kubeconfig-export exit 1 сохранён: используется явный internal-IP
profile с независимой проверкой exact owned node, CA/name, readiness и network.
Root Go suite не повторялась: production Go/SQL не менялись; прежний root PASS
не объявляется новым. Общий historical audit/govulncheck также не запускались.

Private PEM/keys/operator kubeconfig и binary artifacts в пакет не включены.
Журналы содержат только пути к удалённым temporary credentials, public requests,
certificate hashes/subjects и audit metadata/objects. CA private key не покидал
node. Node, обе owned networks, PG и временные runtime files удалены. Подготовленные
kind/kubectl остаются в /tmp как разрешённый tool cache.
