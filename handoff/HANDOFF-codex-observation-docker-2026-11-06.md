# ObservationWitness collection v1: Docker и реальный Kubernetes

06.11.2026. По указанию владельца разрешены загрузка и работа с актуальными
обычными официальными Docker-образами. Alpine не использовался. Работа и
саморевью выполнены одним Codex; общий аудит отложен владельцем.

**Результат:** реальные Witness и Checker в отдельных контейнерах прошли
collection → сохранение bytes → Ed25519/DSSE verification над PostgreSQL 18.6
и настоящим Kubernetes API. Два наблюдения, present и absent, перепроверены
OpenSSL и Go Checker. Неправильный ключ, payloadType и изменённая подпись дали
invalid. Collection proof по-прежнему запрещён для терминальной финализации;
Attempt осталась verifying. FW-03/FW-04 не изменены.

## Код и локальные коммиты

В этой рабочей копии отсутствовал `.git`. Создана новая локальная ветка
`codex/observation-live-20261106`. Старые commits/objects не восстановлены.

- `3a41695f` — импорт предоставленного снимка, включая прежнее саморевью
  загрузчика конфигурации; это новая исходная точка, без заявления об аудите.
- `140141ad` — явные `--postgres-image` / `--process-image`, проверка обоих
  локальных образов до создания стенда и запуск только по замороженному image ID.
- `80547f12` — собственная internal-сеть, явный subnet/gateway, read-only DNS
  alias node и отдельный профиль внутреннего API endpoint; регрессии отказов.

Автор новых коммитов — `Codex <codex@local.invalid>`; пользовательская Git
identity в этой среде не была настроена. Push не выполнялся.

Production Go, SQL 001–013 и прежние evidence packets в этом срезе не менялись.
Изменён только observation conformance runner, его тесты и документация.
Недостающие Go-модули скачаны в отдельный cache по существующим go.mod/go.sum;
обновления версий зависимостей не выполнялись.

## Окружение и воспроизводимость

| Компонент | Фактически наблюдалось |
|---|---|
| Docker Engine | 26.1.5, cgroup v2/systemd, Debian 13 host |
| Go host / обычный Go container | go1.27.3 linux/amd64; container Debian 13.7 |
| PostgreSQL | 18.6, Debian 18.6-1.pgdg13+2 |
| kind / Kubernetes server | kind v0.33.0; API `/version`: v1.37.0 |
| kubectl | v1.37.1; официальный checksum проверен |

`postgres:latest` и `golang:latest` разрешены один раз до эффекта, затем
используются immutable local IDs с `--pull=never`. Точные RepoDigests, image IDs,
версии и checksums инструментов сохранены в
[prepared-images.json](OBSERVATION-LIVE-codex-2026-11-06-evidence/prepared-images.json)
и [tools.json](OBSERVATION-LIVE-codex-2026-11-06-evidence/tools.json).
Обычный Go image был отдельно запущен без сети; `/etc/os-release` подтвердил Debian.
Подготовленные образы и cache оставлены для следующих прогонов.

Финальная команда, exit 0, 82.05 s:

```sh
python3 -I -B conformance/observation/check.py --unit --kind \
  --kind-bin /tmp/aprime-tools/bin/kind --kubectl-bin /tmp/aprime-tools/bin/kubectl \
  --kind-subnet 172.30.221.0/24 --kind-internal-endpoint \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-output
```

Subnet — пример из этого прогона: оператор обязан выбрать незанятый private /24.
Cache runner — `/tmp/aprime-pg-modcache`; настройки модулей offline при проверках.
Новые output directories обязательны. Инструменты подготовлены в `/tmp`, без
установки системных пакетов. Бинарные artifacts вынесены из evidence в отдельный
временный cache; их SHA-256 записаны. Приватные ключи, клиентские сертификаты и kubeconfig
и все контейнеры/сети одноразовых стендов удалены после прогонов.

## Исправления, воспроизведение и саморевью

**KD-01 | P2 | confirmed/resolved** — `kind_stand.py:50@140141ad`:
автовыбор Docker subnet отказал из-за пересечения default pools. Самая первая
попытка сохранена как exit 1; PG cleanup true. Теперь требуется явный private
IPv4 /24, проверяемый до команд. В inventory Docker выбранный /24 не пересекался
с существующим `172.17.0.0/16`. Глобальные настройки daemon и прежние сети не меняются.

**KD-02 | P2 | confirmed/resolved** — pinned node image, entrypoint
`enable_network_magic`: internal bridge не имеет default route; docker_host_ip
был пустым, iptables-restore завершался exit 2 до systemd. Это подтверждено
минимальным retained-node запуском без application, с последующей очисткой.
Собственная сеть получает явный gateway, а только node этого стенда — read-only
hosts mapping для `host.docker.internal`. Подписи, TLS проверки и runtime
credentials этим не изменены. Host DNS и image filesystem не патчились.

**KD-03 | P2 | confirmed/resolved в отдельном профиле** — cluster стал Ready,
затем stock kind завершился exit 1 при экспорте published API port: у internal
Docker network поле Ports было пустым. Ошибка не скрыта и не объявлена exit 0.
В явном `--kind-internal-endpoint` распознаётся только этот конкретный финальный
export failure; код и причина остаются в `kind-report.json`. Другие ошибки
отказывают. Экспортируется собственный internal kubeconfig, node проверяется
по live state, image ID, cluster label, exact сети и /24. API получает один
заданный endpoint; TLS, `/readyz`, server version, RBAC и audit проверяются реально.
Новый endpoint выбирается до challenge, runtime transport fallback не добавлен.
Положение export после setup/readiness сверено с
[исходником kind v0.33.0](https://github.com/kubernetes-sigs/kind/blob/v0.33.0/pkg/cluster/internal/create/create.go).
Успех stock loopback-export в этой среде остаётся незаявленным.

Саморевью включило полный diff, отрицательные ветви подготовки образов и subnet,
отказ от игнорирования произвольных kind ошибок, ограничение внутренней сети,
read-only mount, неизменность Go/SQL и конечный cleanup. Три новых kind-мутанта
обнаружены именованными оракулами: игнорирование ошибки kubeadm, снятие `--internal`
и разрешение записи hosts mapping. Два image-мутанта проверяют отказ до создания
контейнера при отсутствии process image и запрет запуска по mutable tag.

## Наблюдавшиеся проверки

| Проверка | Результат |
|---|---|
| Root `go build -buildvcs=false ./...` | exit 0 |
| Root `go vet -buildvcs=false ./...` | exit 0 |
| Root `go test -buildvcs=false -race -count=1 -json ./...` | exit 0; 30 пакетов PASS |
| Тот же race в обычном `golang:latest`, source/modules read-only, network none | exit 0; 30 пакетов PASS |
| `gofmt -l .`, Python AST, `git diff --check` | пусто / PASS |
| Финальный `--unit` | PASS; пять Python tests, targeted Go race, 6/6 прежних Go-мутантов |
| Новые семантические мутанты image/kind | 2/2 и 3/3; без syntax/build failures |
| SQL на latest PostgreSQL | 18 именованных cases, включая collection-guard mutant; 2 legacy metadata regressions |
| Отдельный `--postgres` process profile | exit 0; labelled fake HTTPS API; реальные Go processes, mTLS PG и криптография |
| Реальный kind internal profile | два успешных process-прогона; финальный включает unit и `/version` |
| Kubernetes RBAC | реальные create/update/patch/delete/secret → пять HTTP 403 |
| Kubernetes audit | два GET; только `/apis/apps/v1/namespaces/test-ns/deployments/test-app` от Witness |
| Криптография и isolation | два valid, три invalid, OpenSSL checks; Checker не прочитал Witness signing key |
| Конечное состояние | Attempt verifying; collection finalization refused; private files removed; PG/kind cleanup true |

SKIP/пакеты без тестов из root JSON сохранены и не учитываются как runtime
свидетельство. Первый container-race запуск не мог выполнить тестовые binaries
из tmpfs noexec: RED сохранён. Исправлен только тестовый mount на `exec`, после
чего тот же исходный код прошёл race. Промежуточные неуспешные kind прогоны,
диагностика, команды и exit codes также сохранены.

В [evidence](OBSERVATION-LIVE-codex-2026-11-06-evidence/) есть исходные stdout/stderr,
SQL transcripts, реальные audit events, snapshots текущих runner-ов, source hashes
и manifest SHA-256. Старые packets и их hashes не обновлялись.

## Границы результата и следующий шаг

Это авторская проверка collection v1 на реальном Kubernetes. Реплики fixture
равны нулю; Pod execution, причинность эффекта и desired-state matching не
проверялись. FW-03/FW-04, терминальная аттестация, Executor/PEP, полный Controller,
KMS/HSM, Argo и HA/restore остаются TARGET.

Общий исторический аудит, govulncheck и полный набор пяти live PG baselines
здесь не запускались по текущему приоритету владельца. Прежняя Git history для
проверки старых pinned revisions не восстановлена. Новая локальная история
сохраняет текущую работу, без переоценки исторической приёмки.

Следующий продуктовый шаг — согласованная политика matching/selection FW-03/FW-04
для этого подписанного observation, прежде чем разрешать терминальный исход.
