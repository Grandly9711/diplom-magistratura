# Executor PEP evidence — Codex, 07.11.2026

Саморевью одного автора; независимая приёмка и общий аудит отложены владельцем.
База `c8aa2b4d`, основная реализация `4e937e51`. Новые evidence созданы отдельно;
ни один исторический пакет или прежний SQL не переписывался.

Это **первый Create-срез над isolated gate 001 + 003**, с synthetic privileged
preparation/claim/reservation/qualification, реальными DSSE, primary PostgreSQL
и loopback mTLS HTTP. API fixture не является Kubernetes. Мост к operationstore
`001–014`, real producers, signed policy loader/enrollment и production CLI
остаются OPEN. Полный контракт и команды —
[conformance README](../../conformance/executor/README.md), выводы —
[handoff](../HANDOFF-codex-executor-pep-2026-11-07.md).

| Артефакт | Статус / что наблюдалось |
|---|---|
| `command-binding-red.json`, `binding-disabled.go.snapshot` | Реальный RED: пять подмен достигли consume/I/O при снятом comparison |
| `root-go/` | build/vet/race exit 0, 38 packages PASS, gofmt пустой; exact commands и stdout/stderr |
| `live-run1/` | **FAILED:** ошибочная pin fixture не достигла нужного post-consume участка; cleanup=true |
| `live-run2/` | 10/10, cleanup=true; промежуточный профиль |
| `live-run3/` | 15/15, cleanup=true; добавлены stale и actual lost COMMIT |
| `live-run4/` | 15/15 после итоговых Go правок, cleanup=true |
| `live-run5/` | Финальный тот же 15-case протокол + source hashes и actual use/hold reads; cleanup=true |
| `mutation-run1/` | **NOT ACCEPTED:** noexec tmpfs не позволил запустить test binary; это не обнаружение мутанта |
| `mutation-run2/` | 8/8 семантических отключений обнаружены named tests с ожидаемой диагностикой |
| `sources/`, `source-manifest.json` | Exact snapshots с хэшами зависимостей runtime/runner, без compiled/private artifacts |
| `packet-manifest.json` | Хэши содержимого этого нового пакета, кроме самого manifest |
| `cleanup.json` | Финальные read-only проверки отсутствия owned Docker ресурсов |

`root-go/race.stdout` — Go JSON events. Единственный named SKIP:
`TestGroovyRuntimePreservesShellCommand` (нет Groovy runtime). Пакеты без test
files не считаются live evidence. Root environment: GOTOOLCHAIN=local,
GOPROXY=off, GOSUMDB=off, GOMODCACHE=/tmp/aprime-pg-modcache,
GOCACHE=/tmp/diplom-go-cache. Версии зависимостей сохранены.

Финальный live report включает pinned ordinary Docker image IDs, Go/OpenSSL/
PG versions, binary digest, command/process results, exact request URI/body
digests и primary `stateReads`. В частности, потеря ответа COMMIT оставляет
`unused,use_authorized` при отсутствии HTTP и `UseCommitted=false`. Последнее
означает неполученное подтверждение, **не доказательство unused**. Повтор отказывает.

`public/*.json` содержит retained Expected, exact template, operator fixture
policy, public Ed25519 keys и artifact signed bytes. Release envelope/material
поступает в DB preparation по исходникам runner. В runtime mounts доступны
только DB/Mutate client credentials, не release/artifact signer keys.
В evidence нет приватных PEM/ключей. В журналах могут встречаться пути к уже
удалённым temporary test keys; это не материалы ключей. Клиентские и signer
ключи жили только во временном owned stand и удалены.

`live-run5` записывает `sourceDigests` до запуска; они должны совпадать с
`source-manifest.json` и рабочими исходниками. Основные Go sources совпадают с
`4e937e51`; следующее дополнение меняет только журнал Python runner и этот
пакет/документацию. Две SQL COMMENT ON добавлены после run4, присутствуют в
финальном run5; executable SQL semantics между ними не менялись.

Мутанты выполняются в disposable source copies в Docker `--network none`;
loopback HTTP fixtures доступны внутри контейнера. Все detection records
требуют named `fail` и конкретную invariant diagnostic. Compile, setup и
несвязанный test failure не принимаются. Во время отрицательных тестов
снятые проверки достигают запрещённого локального поведения; это intentional
RED в копии, рабочая реализация не подменялась.

HTTP 201 не является доказательством deployment success, ResourceBinding или
NO_EFFECT. Artifact permission не доказывает OCI provenance/transparency.
DB flags и текст qualification не доказывают подписи/production enrollment.
Отдельный PG fault proxy — test-PKI failure injection, не MITM security proof.
