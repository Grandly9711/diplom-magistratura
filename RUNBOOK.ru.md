# NeGNU SHUE — команды и протоколы локальных стендов

<details>
<summary>На других языках</summary>

**Русский** · [English](RUNBOOK.en.md) · [简体中文](RUNBOOK.zh-CN.md)

</details>

<a id="a--команды-и-протоколы-локальных-стендов"></a>

[Обзор системы](README.md) · [Справочник сущностей](docs/wiki/entities.ru.md) · [Диаграммы и алгоритмы](docs/wiki/workflows.ru.md)

Здесь собраны подробные команды и описания опытов из прежнего README. Для воспроизведения сверяйте профиль, ревизию и входы с отчётом соответствующего стенда. Начать знакомство с текущими модулями можно с [карты системы](README.md#modules).

**SHUE** — Service Hosting and Unified Execution («Размещение и унифицированное исполнение сервисов»).

**Основной профиль — Kubernetes и Argo CD.** Argo CD применяет Deployment и запрос `DeploymentVerification` из Git. NeGNU SHUE независимо проверяет подписанное разрешение выпуска, состояние реплик и фактический образ целевого контейнера в каждом Pod. Запись ограничена статусом запроса.

[Руководство по запуску](cmd/negnu/OPERATIONS.md) · [Манифесты Argo CD](k8s/argocd/negnu) · [Проверка отчёта](internal/aprime/application/argoverify/report.go)

**Ведётся разработка** профилей Podman, FreeBSD Jails с BastilleBSD и проверки доступности сервисов в P2P-сетях.

Проект — магистерская работа ДГТУ по верификации результатов развёртывания приложений в Kubernetes на основе независимого свидетеля состояний.

**Самостоятельный режим.** Сценарии с `SecureWorkload`, Guard и Executor используют собственный механизм исполнения. У одного Deployment должен быть один владелец. [Контроллер приёмки SecureWorkload](cmd/aprime-secureworkload-intake/OPERATIONS.md) формирует запрос для Git и наблюдает его в Kubernetes. Отдельная команда `plan` готовит черновик после приёмки через шлюз 041. В руководстве приведены пример приложения Argo CD, проверка в Podman и сборка для FreeBSD.

Для подготовки двух экземпляров SecureWorkload Retain запустите локальную проверку образа, профилей и манифестов в Docker.

```sh
python3 -I -B conformance/retainpackage/run-docker.py
```

[Пакет двух реплик и входы целевого стенда](k8s/argocd/retain-pair/README.md) · [Проверенные исходники и четыре прогона Retain](handoff/retain-2026-11-27/README.md)

Когда готовы профили для стенда, сверьте их с независимой регистрацией. Укажите файл регистрации и три каталога с публичными файлами для API двух реплик и общей БД. Проверку можно выполнить до создания Secret. [Состав каталогов и смысл результата](k8s/argocd/retain-pair/README.md#сверка-профилей-с-регистрацией)

```sh
python3 -I -B k8s/argocd/retain-pair/check-profiles.py "$ENROLLMENT" "$PUBLIC_API_A" "$PUBLIC_API_B" "$PUBLIC_DB"
```

<a id="терминальный-журнал-a"></a>

## Терминальный журнал «NeGNU SHUE»

Откройте демо из корня проекта. Для запуска достаточно Python 3.12+ со стандартной библиотекой.

```sh
python3 -I -B scripts/negnu.py
```

Чтобы прочитать сохранённый журнал curl/Python обычным текстом, выполните

```sh
python3 -I -B scripts/negnu.py --plain --input aprime-tui-cicada/transport.jsonl
```

После сборки команд «NeGNU SHUE» можно передать stdout исторической проверки в журнал. Здесь `config`, `expected` и `envelope` — пути к трём входным файлам проверяющего. В Bash `pipefail` сохраняет ошибку команды проверки в статусе конвейера.

```bash
set -o pipefail
tmp/bin/aprime-pod-outcome-verify "$config" "$expected" "$envelope" | python3 -I -B scripts/negnu.py --input -
```

Через тот же вход можно читать JSONL решений Retain. Карточка доверия показывает режим и время исходной проверки. Код завершения просмотрщика относится к чтению отчёта. [Форматы отчётов, управление и темы](aprime-tui-cicada/README.md)

<a id="текущая-реализация"></a>

## Текущая реализация

| Компонент | Точка входа и граница |
|---|---|
| Release authorization и Guard | `aprime-release-check` проверяет release envelope. Admission и Guard реализованы через отдельные scoped вызовы в [освобождение](conformance/releaseadmission/README.md) |
| Исполнитель v2 | `aprime-executor-v2`, однократный допуск перед изменением Kubernetes |
| Защита восстановления | `aprime-dispatch-proxy` и независимый журнал разрешений для защищённого Create. [Развёртывание и восстановление](sql/dispatchfence/README.md) |
| ObservationWitness | `aprime-pod-witness`, независимое чтение и подписанное наблюдение Running Pod |
| Итоги | `aprime-pod-outcome-freeze` и `aprime-pod-outcome-sign`, фиксация точных байтов и подпись через KMS |
| Потребитель | `aprime-pod-outcome-verify` для офлайн-проверки и `aprime-pod-outcome-current` с независимым floor |
| Государство доверия | `aprime-pod-trust-state-job`, `aprime-trust-state-serve`, `aprime-pod-trust-state-delivery-relay` и `aprime-pod-trust-state-delivery-job run-next`. [Автоматическая доставка v2](handoff/APRIME-V2-DELIVERY-DISPATCH.md) и [расписание в Docker Compose](scripts/docker-delivery/README.md) |

В самостоятельном режиме OperationStore 036 связывает намерение с UID и поколением `SecureWorkload`. По миграции 037 можно получить сведения о попытке, а шлюз 041 готовит черновик плана. В основном профиле проверка работает через `DeploymentVerification`. Для него отдельно остаётся сквозное испытание с действующими контроллерами Argo CD и Kubernetes. [Миграции](sql/operationstore/README.md) · [SQL и права приёмки CR](sql/operationstore/036_secureworkload_intake.sql) · [Сводное состояние](docs/wiki/records/handoff/PROJECT-STATUS-2026-11-11.ru.md)

Публикацию статуса `SecureWorkload` и его отображение в Argo CD можно проверить до развёртывания. В одноразовом Docker-контейнере «NeGNU SHUE» проверяет архивную DSSE, квитанцию записи и привязку к поколению ресурса. Стенд проверяет раздельные права на `spec` и `/status` и передаёт девять снимков из Kubernetes API в CLI Argo CD.

```sh
sh conformance/gitopshealth/run-docker.sh
```

Каталог с результатами выводится при запуске. В сообщении `Healthy` для подписанного результата указано время исторической проверки. Текущее доверие оценивает команда `aprime-pod-outcome-current`. [Сценарии, журналы и границы проверки](conformance/gitopshealth/README.md)

Тот же стенд проверяет восстановление публикации после перезапуска. Издатель сверяет сохранённую регистрацию с отдельно полученной контрольной суммой SHA-256, проверяет подпись отчёта, UID и поколение ресурса. В опыте издатель обнаружил изменение времени квитанции на одну микросекунду до записи статуса. [Измерения до и после исправления](docs/publication-recovery.md) · [Формат регистрации и команды CLI](conformance/podoutcomeverify/README.md#сохранение-и-восстановление-публикации)

Команда `aprime-secureworkload-status run-once API_PROFILE PUBLICATION_DIR` публикует проверенный исторический результат в `/status` одного заранее зарегистрированного ресурса. Стенд запускает её отдельными процессами с правами на одно имя и сохраняет журнал запросов Kubernetes API. Команда собирается в собственном Go-модуле. [Профиль API, сборка и повторный запуск](conformance/gitopshealth/README.md#разовая-публикация-из-командной-строки) · [Результаты опыта](docs/secureworkload-status-command.md)

Первую запись и повтор можно сверить офлайн. В переменной `replay` укажите каталог `gate/status-replay` из отчёта полного стенда.

```sh
python3 -I -B conformance/gitopshealth/check-status-replay.py "$replay/capture" --verified "$replay/verified.json" --api-group aprime.example.test --writer aprime-publish-one
```

Результат показывает для каждого запуска квитанцию, версию объекта и число подтверждённых записей в аудите API. [Сбор наблюдений и коды выхода](conformance/gitopshealth/README.md#сверка-первой-записи-и-повтора)

Регистратор принимает stdout штатной команды `aprime-pod-attestation-read` целиком в `receipt.json`. Привязку UID и поколения ресурса оператор передаёт отдельно. Права читателя в схеме OperationStore можно проверить на одноразовом PostgreSQL из корня проекта.

```sh
sh conformance/gitopshealth/check-store-access.sh
```

[Формат экспорта и порядок регистрации](conformance/podoutcomeverify/README.md#экспорт-квитанции-из-operationstore) · [Наблюдения за ролями PostgreSQL](conformance/gitopshealth/README.md#права-на-чтение-квитанции)

Первую приёмку CR можно повторить на том же наборе наблюдений Kubernetes API. Укажите в переменной `gate` подкаталог `gate` из выведенного выше пути `Reports`. Команда запускает одноразовый PostgreSQL, одновременно подаёт две копии одной заявки и прослеживает связь каждого принятого поколения с операцией планировщика.

```sh
python3 -I -B conformance/releaseadmission/check-workload-intake.py --observations "$gate/intake-observations"
```

[Условия и наблюдаемые отказы](conformance/releaseadmission/README.md#первая-приёмка-secureworkload)

Чтобы проверить принадлежность попытки операции, укажите новый каталог результатов в том же стенде. Тест проходит от двух поколений CR до двух попыток в PostgreSQL и проверяет отказ при предъявлении квитанции другой операции. Каталог `$gate/store-publication/capture` содержит отдельный опыт публикации ранее подписанного результата в локальном Kubernetes API.

```sh
python3 -I -B conformance/releaseadmission/check-workload-attempt.py --observations "$gate/intake-observations" --output "$gate/attempts"
```

[Привязка попытки в PostgreSQL](conformance/releaseadmission/README.md#попытка-принятой-операции) · [Команда регистрации по двум источникам](conformance/podoutcomeverify/README.md#регистрация-по-попытке-operationstore)

Чтобы проверить удаление `SecureWorkload` с уже открытым допуском, запустите из корня два одноразовых стенда одной командой. Для каждого запуска нужен новый каталог.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --output "$PWD/tmp/retain-check"
```

Стенд удерживает CR в локальном Kubernetes API и в это же время обращается к PostgreSQL 037. Издатель прекращает запись статуса при удалении. В опыте работник смог создать первую попытку, пока отдельный запрос уполномоченной роли явно не закрыл операцию. Результаты доступны в `store.jsonl`, `api/store-publication/capture/` и `api/health.jsonl`. [Порядок проверки Retain](conformance/releaseadmission/README.md#удаление-cr-при-открытом-допуске) · [Измерения и границы вывода](docs/secureworkload-retain-2026-11-26.json)

Отдельно можно закрыть допуск после резерва или после записи маркера отправки. Каждый запуск создаёт новый частный API и новую БД.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage reserved --output "$PWD/tmp/retain-reserved"
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage marked --output "$PWD/tmp/retain-marked"
```

В первом случае отмена блокирует создание маркера. Во втором маркер сохраняется, а уже начатая операция остаётся `indeterminate`. Состояние попытки и использования маркера можно сверить с отдельным аудитом запросов к Deployment. [Сценарии, роли и журналы](conformance/releaseadmission/README.md#закрытие-допуска-до-и-после-маркера) · [Результаты трёх запусков](docs/secureworkload-dispatch-2026-11-26.json)

Для случая, когда PostgreSQL уже выдал одноразовое разрешение, запустите стенд и сверьте его журнал с аудитом частного Kubernetes API.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage authorized --output "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/check-authorized-use.py "$PWD/tmp/retain-authorized"
```

Пока у CR был `deletionTimestamp`, Go-адаптер исполнителя ещё читал выданное разрешение. После явного закрытия допуска в PostgreSQL чтение завершилось отказом. [Условия и границы опыта](conformance/releaseadmission/README.md#удаление-после-выдачи-разрешения-в-postgresql)

Чтобы проверить отмену в процессе отправки, запустите штатный Go-исполнитель с PostgreSQL и частным Kubernetes API в Docker. Выберите новый каталог для каждого прогона.

```sh
python3 -I -B conformance/releaseadmission/check-inflight.py --output "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/test-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
```

После установки TLS явная отмена привела к отказу повторного чтения допуска и нулю POST. С открытым допуском тот же API принял один Deployment с нулём реплик. [Сценарии и журналы](docs/security-local.md#отмена-между-tls-и-записью-http)

Закрытие допуска при удалении SecureWorkload проверяют на локальных Kubernetes API и PostgreSQL. Отдельный обработчик Retain читает один зарегистрированный UID. PostgreSQL связывает его с ранее принятым планом. Для каждого прогона укажите новый каталог.

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --with-retainer --output "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
```

На стенде первая обработка удаления закрыла допуск. После перезапуска второй процесс получил квитанцию первоначального закрытия. В контрольном профиле с одним издателем статуса допуск оставался открытым до ручной отмены. Для обоих профилей финализатор стенда удерживал объект в API. [Условия и результаты](docs/security-local.md#закрытие-допуска-при-удалении-secureworkload) · [Команды контрольного опыта](conformance/releaseadmission/README.md#автоматическое-закрытие-допуска-retain)

В профиле Retain v2 процесс сам устанавливает финализатор до резерва попытки. На Linux с Docker следующий опыт проверяет удаление последнего финализатора, закрытие допуска на первичной БД и последующий ответ API `404`. Используйте новый каталог отчёта при каждом запуске.

```sh
run=$(mktemp -d "$PWD/tmp/secureworkload-XXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case sole --output "$run/sole"
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$run/sole"
```

[Результаты и границы опыта](docs/security-local.md#финализатор-secureworkload) · [Повтор всех сценариев и условия регистрации](conformance/releaseadmission/README.md#финализатор-retain-v2)

Две реплики Retain можно проверить на одном UID и плане. Стенд сверяет запись закрытия в PostgreSQL и список финализаторов в ответе Kubernetes после перезапуска. Для каждого запуска укажите новый каталог.

```bash
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case pair --output tmp/retain-pair
```

[Результаты для двух реплик](docs/security-local.md#две-реплики-retain) · [Команды проверки восстановления](conformance/releaseadmission/README.md#проверки-восстановления-retain)

Для проверки учёта запросов приложения запустите локальный HTTP-контроль. В примере клиент получает тайм-аут на одном из девяти GET. Первая команда проверяет сам стенд, вторая возвращает код 1 за измеренный отказ.

```sh
mkdir -p "$PWD/tmp"
out=$(mktemp -d "$PWD/tmp/retain-http.XXXXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case failover --application-control one-timeout --output "$out/run"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/run"
```

[Окна наблюдения, коды возврата и формат журналов для кластерного теста](conformance/releaseadmission/README.md#запросы-приложения-во-время-восстановления)

Для проверки времени восстановления Retain достаточно Python 3.11 или новее. Первый архив содержит пять прогонов с метками API и БД. Второй позволяет также измерить, когда стенд получил первую строку `released` от вернувшейся реплики.

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-times-2026-11-27.zip
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip
```

[Интервалы API и БД](docs/security-local.md#время-закрытия-плана-и-возврата-реплики) · [Получение ответа вернувшейся реплики](docs/security-local.md#когда-вернувшаяся-реплика-сообщила-released)

Чтобы пересчитать число соединений Retain с PostgreSQL и время подготовки каждой сессии по четырём локальным прогонам, выполните следующую команду. [Условия опыта и результаты](docs/security-local.md#соединения-retain-с-postgresql)

```sh
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip
```

Сравнение одного и двух объектов Retain на общей PostgreSQL можно пересчитать по сохранённым наблюдениям.

```sh
python3 -I -B conformance/releaseadmission/retain_queue_evidence.py conformance/releaseadmission/testdata/retain-queues-2026-11-27.zip
```

[Измерения очереди и времени SQL](docs/security-local.md#очередь-retain-и-общая-база) · [Повтор локального опыта](conformance/releaseadmission/README.md#нагрузка-на-несколько-объектов-retain)

Полный GitOps-стенд также проверяет судьбу заранее созданного Deployment при удалении и пересоздании CR. В переменной `gate` укажите подкаталог `gate` из напечатанного каталога отчётов. Команда сверяет UID, спецификацию и пять ответов читателю с аудитом Kubernetes API.

```sh
python3 -I -B conformance/gitopshealth/check-retained-deployment.py "$gate/existing-deployment/capture"
```

[Условия и критерии Retain для существующего Deployment](conformance/gitopshealth/README.md#сохранение-существующего-deployment-при-удалении-cr)

Для подготовки первого кластерного опыта есть отдельная проверка манифестов. В одноразовом Docker-контейнере Kustomize собирает права издателя и ресурс `test-ns/release`, а CLI Argo CD читает полученную конфигурацию. Команда работает без кластера.

```sh
sh conformance/gitopshealth/run-docker.sh --manifests-only
```

[Состав манифестов и входы для кластерного опыта](conformance/gitopshealth/README.md#подготовка-манифестов-без-кластера) · [Сборка OCI-образа издателя и проверенные SHA-256](docs/secureworkload-status-command.md#воспроизводимая-сборка-для-испытания-издателя)

Для статьи и защиты собраны методика опытов, исходные измерения, план презентации и текст доклада. [Экспериментальные результаты «NeGNU SHUE»](docs/experiments-for-publication.md)

<a id="сборка-и-проверки"></a>

## Сборка и проверки

Ежедневная проверка зависимостей и объявленных сетевых точек формирует Markdown и JSON, сопоставляет находки с CISA KEV и показывает изменения манифестов Kubernetes и профилей доставки. [Запуск, границы покрытия и коды завершения](docs/security-monitoring.md)

В среде сборки используйте версию Go из корневого манифеста. Второй вызов собирает отдельный модуль издателя. [go.mod](go.mod)

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-status .
tmp/bin/aprime-verify --help
```

`aprime-verify` проверяет Ed25519-подпись DSSE и ожидаемый дайджест payload. Для проверки полного результата развёртывания используйте соответствующий v2 consumer с собственными публичными корнями и ожидаемыми параметрами. [Режимы consumer](conformance/podoutcomeverify/README.md)

Для чтения результата Pod сопоставьте `EvidenceReceivedAt` (время регистрации свидетельства), `ImageID`, `AsOf` и `CurrentTrust`. Исторический CLI может завершиться успешно при `CISuccess=true, CurrentTrust=false`. Текущий режим возвращает `Outcome.CurrentTrust=true` только при подтверждённой свежести и сохранении контрольного состояния. При отказе CLI завершает работу с ошибкой и пустым stdout.

```sh
go test -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

В опыте с окном свежести 20 секунд текущая проверка впервые отказала через 15 секунд после публикации отзыва. Через 18 секунд явный контрольный GET получил подписанную ревизию 4. Работник, взявший задание до обновления реплики, получил ревизию 3 и записал `attention_required`. Повторный `RunNext` после обновления не сделал нового GET. Работник, впервые запущенный после обновления, завершил задание за один GET. [Временная шкала, восстановление и проверка двух кластеров](docs/trust-revocation.md)

Gate проверяет сборку, форматирование, Go-тесты с детектором гонок, политику проверки evidence и исторический протокол на закреплённой ревизии `45512a8`. Укажите новый каталог отчёта. Для живых PostgreSQL-проверок существует отдельный параметр `--live-postgres` и используются одноразовые Docker-стенды. В этом режиме проверяются пять новых протоколов PostgreSQL. Сверяются код завершения Go, именованные тесты, завершающее событие пакета и обязательные наблюдения каждого модуля. В команде сохраняется имя переменной одноразового маркера. Для отдельной проверки уже полученного каталога запустите `python3 -I -B conformance/operationstore/postgresql/check-receipts.py <каталог>`.

```sh
python3 -I -B scripts/check-aprime.py --output tmp/aprime-security-01
python3 -I -B scripts/check-aprime.py --live-postgres --output tmp/aprime-pg-01
```

Отдельный runner публикации v2 запускает собственный PostgreSQL, kind, KMS и consumer с независимым floor. Для него нужны подготовленные кешированные образы и инструменты. [Запуск и ожидаемые результаты](conformance/truststatejob/README.md)

<a id="локальные-проверки-безопасности"></a>

## Локальные проверки безопасности

| Проверка | Команда | Результат |
|---|---|---|
| Доставка подписанного состояния через SOCKS | `go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation` | События клиента (DNS и попытки подключения), прокси (TCP и CONNECT) и сервера (чтения по GET). |
| Маршрут Tor до взятия задания | `go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation` | `status` читает выбранную ревизию при ошибке маршрута. Проверяются чтения `run-next`, число Claim, состояние очереди и контрольная точка получателя. |
| Очередь Tor, доставка и восстановление после отзыва | `bash conformance/deliveryjob/run-tor-postgres.sh` | Штатные `run-next`, `verify` и `recover`, наблюдения SOCKS и HTTPS, журналы PostgreSQL и байты файла. [Пустой маршрут до Claim](docs/security-local.md#r1-на-postgresql) · [Доставка ревизии](docs/security-local.md#доставка-подписанного-отзыва-на-postgresql) · [Решение клиента после восстановления](docs/security-local.md#отзыв-после-перезапуска-postgresql-и-восстановления-файла) · [Остановка БД политики](docs/security-local.md#остановка-бд-политики-при-доступном-https) |
| Маршруты direct и I2P, сертификат читателя I2P | `go test -count=1 -v -run Before ./conformance/podobservation` | Состояние очереди до и после `run-next`, границы срока сертификата и число попыток подключения к SAM. |
| mTLS и ключ сервера | `python3 -I -B scripts/security/testdata/spki-lab/run.py` | Пять опытов с curl и сервером Python. Счётчики TCP, SOCKS CONNECT и HTTP дополняет причина отказа TLS при отсутствии сертификата или несовместимой версии протокола. |
| Срок сертификата читателя «NeGNU SHUE» | `python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .` | Действующий сертификат допускает GET. Для будущего и просроченного сертификатов ожидается отказ в Open до первого подключения. |
| Наблюдатель и консенсусы | `python3 -I -B scripts/security/test_security_tools.py` | Ноль подключений, зависание, соединения в очереди после выхода клиента, один маршрут для контролей SPKI и свежесть двух одинаковых файлов на заданное время. |
| Сравнение консенсусов Tor | `python3 -I -B scripts/security/tor_consensus_diff.py --demo` | Пример с разницей периодов в час. Для своих данных передайте два сохранённых файла и момент наблюдения через `--at`. |
| Поиск известных уязвимостей и проверка манифестов | `python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01` | Проверяет Go-модули, включая обе команды SecureWorkload, lock-файл Rust и собранные манифесты. Код 1 указывает на находки или ненулевой результат сканера с отчётом, код 2 — на неполную проверку. |

У одинаковых документов `same_signed_content` и код 0 возможны и после `valid-until`. Свежесть указана для каждой копии отдельно, поле `authority_signatures_verified=false` указывает на отсутствие проверки подписей авторитетных серверов Tor. Команда `python3 -I -B scripts/security/scan_local.py all --plan` показывает цели сканирования. [Условия запуска, таблица результатов и журналы](docs/security-local.md)

<a id="структура-и-документация"></a>

## Структура и документация

| Путь | Содержимое |
|---|---|
| `cmd/` | Исполняемые команды «NeGNU SHUE» с явно выбранным профилем |
| `internal/aprime/` | Домен, прикладные сценарии, адаптеры и сборка зависимостей |
| `internal/adapters/postgresql/` | Адаптеры узких контрактов OperationStore |
| `internal/architecture/` | Проверки границ пакетов и импортов |
| `sql/` | OperationStore, dispatch gate, независимый floor и policy head |
| `conformance/` | Тесты контрактов и изолированные прогоны |
| `k8s/jenkins/`, `k8s/ci/` | Изолированная сборка и отдельный observer с ограниченными полномочиями |
| `formal/` | Модели и спецификации |
| `handoff/` | ADR, отчёты и сохранённые журналы проверок |

[Границы пакетов](docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.ru.md) · [Модель угроз](docs/wiki/records/handoff/THREAT-MODEL-2026-10-22.ru.md) · [GitOps и Argo CD](docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.ru.md) · [Контракт аттестации](docs/wiki/records/handoff/ADR-2026-09-29-ATTESTATION-INTEROP.ru.md)

История исходного `main` и ревизии перенесённых пакетов evidence доступны в Git. Инструкции старых отчётов относятся к зафиксированным в них ревизиям.
