# Evidence: release admission/Guard

Авторское саморевью одного Codex; завершение 07.11.2026. Общий аудит и
независимая приёмка отложены. Runtime implementation:
`5c767b22a4e51c35640668cb6c38a5f741933d44`.
Пакет сохраняет дату начала работы в имени; прежние пакеты не переписаны.
[Контракт, результаты и ограничения](../HANDOFF-codex-release-admission-2026-11-07.md).

| Материал | Статус и смысл |
|---|---|
| `context-red.json`, `*.red.snapshot` | Реальный RED: без полного сравнения приняты 30 подмен полей |
| `root-run1/` | Root build/vet/race: 35 пакетов PASS; форматирование, команды и literal outputs в JSON |
| `live-run1/` | NOT ACCEPTED: недоступен default Docker address pool; cleanup=true |
| `live-run2/` | NOT ACCEPTED: ошибка имени SQL-параметра при установке новой `014`; cleanup=true |
| `live-run3/` | NOT ACCEPTED: 6 случаев пройдены, cleanup вызвал отсутствующий Case method; отдельный `manual-cleanup.json` фиксирует удаление только собственного стенда |
| `live-run4/` | NOT ACCEPTED: fixture нарушила существующий UNIQUE, повторно использовав имя Deployment; cleanup=true |
| `live-run5/` | Промежуточные 14/14, cleanup=true |
| `live-run6/` | 18/18, включая три verify→commit race и journal rollback; cleanup=true |
| `live-run7/` | NOT ACCEPTED: после прерывания исчез `/tmp` module cache; runtime не собран и PG не запускался |
| `live-run8/` | Итоговые 18/18 с публичными protocol requests/key; cleanup=true |
| `mutants-run1/` | NOT ACCEPTED: один semantic kill, затем invalid compile-only mutant; он не засчитан, SQL NOT RUN |
| `mutants-run2/` | 7 Go и 2 SQL semantic kills, unmodified SQL baseline PASS, owned SQL stands очищены |
| `cache-restore.json` | Восстановление pinned module cache без изменения go.mod/go.sum |
| `public-oracle.json` | Отдельная OpenSSL-проверка сохранённых exact bytes/key из итогового public request |
| `sources/`, `source-manifest.json` | Точные snapshots/hash runtime и runner; runtime сверяется с `5c767b22` |
| `packet-manifest.json` | SHA-256 файлов пакета, кроме самого manifest |

Поздние success flags не заменяют ранние ошибки: каждый run имеет собственный
report. Compile/setup errors не входят в semantic kills. Ранний cleanup fault
устранён в runner, а удаление его ресурсов сохранено отдельно и не объявлено
автоматическим cleanup=true задним числом.

## Воспроизведение

```bash
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go build -buildvcs=false ./...
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go vet -buildvcs=false ./...
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -count=1 -json ./...
python3 -I -B conformance/releaseadmission/check.py \
  --process-image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.222.0/24 --output /tmp/release-admission-new-run
python3 -I -B conformance/releaseadmission/mutate.py \
  --image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.223.0/24 --output /tmp/release-admission-new-mutants
```

Output должен отсутствовать. Нужны cached ordinary Debian images и pinned module
cache. Каждый образ разрешается в local image ID перед run. Runner не pull'ит
образы/модули, не принимает внешний DB endpoint и создаёт только owned internal
Docker network с отдельным PG. Подробный режим:
[conformance README](../../conformance/releaseadmission/README.md).

Root имеет один named SKIP: `TestGroovyRuntimePreservesShellCommand`, Groovy
runtime unavailable. Потеря ответа COMMIT покрыта fake-port unit test, не реальной
сетевой потерей. SQL template/spec/Plan/session/observation inputs — synthetic
metadata; PostgreSQL, mTLS и DSSE/OpenSSL/Go подписи настоящие. Kubernetes/kind,
historical gate, govulncheck и deployment mutation здесь NOT RUN.

## Публичные данные

`live-run8/public/` содержит PKIX PUBLIC KEY в `.txt` и public request snapshots:
Expected, полный Intent/template, externally prepared policy и frozen material.
Поле `Database` туда не входит. Signing private key и клиентские TLS credentials
находились только в disposable `/tmp` directories/контейнерах и удалены; binary
сохраняется лишь как SHA-256 в report. Public key — не private key и не DB credential.

Payload/envelope в request закодированы Base64 без пересборки. Intake/Guard
получают material из store; `Material` в public request сохраняет bytes сценария
и не утверждает, что service использует caller-supplied material на этих стадиях.
Отрицательные запросы намеренно содержат bad signature/foreign context; их
наличие не является успешной криптографической приёмкой. Время/expiry исторические:
повторный runner генерирует новые keys/requests, а не продлевает эти permissions.

`public-oracle.json` проверяет первый положительный Authorizer request отдельным
OpenSSL над самостоятельно построенным Python DSSE PAE. Key digest, payload
digest и envelope digest сверены с public context и Go receipt. Это отдельная
реализация protocol oracle, а не второй агент или независимый общий аудит.
