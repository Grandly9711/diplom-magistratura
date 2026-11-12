# Расписание доставки v2 в Docker Compose

Примените миграции и зарегистрируйте один поток и получателя по
[инструкции доставки v2](../../handoff/APRIME-V2-DELIVERY-DISPATCH.md).
Профиль рассчитан на Linux Docker с Compose. Оба контейнера используют
host networking для подключения по явно заданным адресам. Подключения к
OperationStore, floor и feed используют существующие настройки mTLS.

[Локальный рабочий контур](WORK-LOCAL.md) содержит готовый порядок регистрации, запуска и проверки.

## Сборка

Передайте локальный Go-образ, подготовленный каталог кеша Go-модулей и тег.
Сборка команд идёт в Docker с отключённой сетью. Итоговые образы содержат
планировщик и один соответствующий worker.

~~~sh
scripts/docker-delivery/build-images.sh \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  "$PWD/tmp/security-tools/modcache" local
~~~

При необходимости задайте `APRIME_GO_CACHE` с путём к существующему кешу
сборки. Скрипт создаёт `aprime-v2-delivery-relay:<tag>` и
`aprime-v2-delivery-consumer:<tag>`.

## Конфигурация пары

Создайте отдельный env-файл для каждого назначения и получателя.
Ниже приведены поля и пример абсолютных путей на Docker-хосте.

~~~dotenv
APRIME_DELIVERY_TAG=local
APRIME_DELIVERY_PURPOSE=outcome_attestation
APRIME_DELIVERY_UID=1000
APRIME_DELIVERY_GID=1000
APRIME_RELAY_INTERVAL=2s
APRIME_RUN_NEXT_INTERVAL=2s
APRIME_RELAY_CONFIG=/srv/aprime/outcome/relay.json
APRIME_RELAY_SOURCE_TLS=/srv/aprime/outcome/relay-source-tls
APRIME_RELAY_FLOOR_TLS=/srv/aprime/outcome/relay-queue-tls
APRIME_CONSUMER_CONFIG=/srv/aprime/outcome/follow.json
APRIME_CONSUMER_FLOOR_TLS=/srv/aprime/outcome/consumer-floor-tls
APRIME_CONSUMER_FEED_TLS=/srv/aprime/outcome/consumer-feed-tls
APRIME_CONSUMER_PUBLIC=/srv/aprime/outcome/public
APRIME_CONSUMER_CHECKPOINT=/srv/aprime/outcome/checkpoint
~~~

Укажите UID/GID непривилегированного пользователя, которому доступны его
конфигурации и ключи. Consumer должен владеть своим каталогом checkpoint и
иметь право записи в него. TLS-каталоги содержат сертификат, ключ клиента и
CA соответствующего подключения. В JSON-конфигурациях используйте пути
внутри контейнеров.

| Контейнер | Пути |
|---|---|
| Relay | `/config.json`, `/source` для OperationStore reader, `/queue` для floor enqueuer |
| Consumer | `/config.json`, `/floor-client` для floor worker, `/feed` для mTLS feed, `/public` для публичных корней и доверенных входов, `/checkpoint` для локального checkpoint |

Compose требует существующие файлы и каталоги. Из всех монтирований право
записи есть только у consumer на `/checkpoint`. Для Witness используйте
`APRIME_DELIVERY_PURPOSE=observation_witness` и его собственные конфигурации.

## Пара для I2P Lab

На целевом хосте подготовьте [общий каталог публикации и read-only feed](profiles/i2p/PUBLICATION.md).

Шаблоны для потока `outcome_attestation` лежат в [profiles/i2p](profiles/i2p/).
Они содержат синтетические регистрации и пины. Для будущего запуска на
Docker-хосте внутри I2P Lab скопируйте `delivery.env.example`,
`relay.json.example` и `follow.json.example` в собственный каталог,
например `/srv/aprime/i2p-outcome`, убрав суффикс `.example`.

1. В `relay.json` задайте реальные `Scope`, `Source` и `Floor` для
   зарегистрированного потока. В `follow.json` замените весь
   `Fetch.Consumer` полной независимой конфигурацией
   `aprime-pod-outcome-current/v2` этой регистрации. Сверьте
   `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID` и
   `SnapshotID` с relay. Используйте действующие floor и checkpoint.
   Для PostgreSQL укажите адреса, доступные с Docker-хоста Lab. Relay
   читает OperationStore и ставит задание на floor отдельными LOGIN.
   Consumer использует свой LOGIN на floor.
2. Приведите пути в JSON к точкам монтирования выше. В `Fetch.Feed.I2P`
   задайте SAM и пути mTLS читателя. `Fetch.Feed.Profile` остаётся
   `i2p_destination_tls`. Из подготовленного `follow.json`, публичных
   Destination и TLS-сертификатов
   [сгенерируйте пару конфигураций feed и run-next](profiles/i2p/PUBLICATION.md#заполнение-feedjson-и-followjson).
   Для DB и SAM используйте сетевую изоляцию I2P Lab.
3. В env задайте реальные пути, UID/GID и тег локальных образов, собранных
   из ревизии с I2P feed. У примера отдельное имя проекта
   `aprime-i2p-outcome-delivery`. Обе службы запускаются сразу и затем
   через `2s` после выхода каждой команды. Бюджет чтения `8s` в примере
   ограничен исходным 30-секундным окном публикации.

Офлайн-проверка примеров из корня проекта выполняется установленными
Python, Go и Compose. Compose только строит модель конфигурации с
заведомо отсутствующим сокетом Docker Engine.

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py
go test -mod=readonly -buildvcs=false -run '^TestI2PScheduleProfile$' \
  ./internal/aprime/bootstrap/deliverydispatch
~~~

Для проверки на кешированных модулях используйте `GOPROXY=off`,
`GOSUMDB=off`, `GOTOOLCHAIN=local` и подготовленный `GOMODCACHE`.
Живой прогон расписания с I2P остаётся `NOT RUN`.

## Пара для Tor Lab

На целевом HTTPS-узле подготовьте [общий каталог publisher и Tor feed](profiles/tor/PUBLICATION.md).

Для потока `outcome_attestation` используйте
[шаблоны Tor](profiles/tor/) с общей `compose.yaml`. Скопируйте
`delivery.env.example`, `relay.json.example` и `follow.json.example`
на Docker-хост внутри Tor Lab, например в `/srv/aprime/tor-outcome`,
убрав суффикс `.example`. В примере используются синтетические пины
и регистрации, имя проекта `aprime-tor-outcome-delivery` и тег образов
`tor-lab`.

1. Заполните `relay.json` для зарегистрированного потока. В `follow.json`
   замените весь `Fetch.Consumer` независимой конфигурацией consumer.
   Сверьте `ServiceID`, `IncarnationID`, `CheckpointID`,
   `EnrollmentID` и `SnapshotID` с relay. Используйте действующий
   floor и соответствующий файловый checkpoint. Укажите три отдельных
   PostgreSQL LOGIN для чтения подтверждённой публикации, постановки
   задания и выполнения задания. Соединения с БД идут по явно заданным
   адресам mTLS в частном контуре Lab.
2. Оставьте `Fetch.Feed.Profile=tor_exit_tls` и заполните
   [пины Tor feed](../../handoff/APRIME-V2-DELIVERY-DISPATCH.md#доставка-снимка-доверия-v2-через-tor).
   В шаблоне `Tor.SOCKSAddress` указывает на выделенный listener
   Whonix-Gateway `10.152.152.10:9153`. Для этого адаптера listener
   должен принимать SOCKS5 `NO AUTHENTICATION REQUIRED` и быть доступен
   только из Tor Lab. При смене origin или SOCKS-адреса
   пересчитайте `RouteDigest`. Поместите отдельное удостоверение читателя
   в каталог, смонтированный в `/feed`. Relay не получает этот каталог.
   Host networking использует сетевую изоляцию Tor Lab, описанную в
   [плане стенда](../../handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md).
3. Задайте реальные пути, UID/GID и тег локальных образов. Обе службы
   начинают сразу и запускают следующий вызов через `2s` после выхода
   предыдущего. Бюджет ожидания `8s` в примере ограничен подписанным
   30-секундным окном события. Для команд запуска, просмотра журналов и
   остановки используйте этот env-файл и имя проекта из него.

Офлайн из корня проекта выполните статический рендеринг и проверку
совместимости JSON с загрузчиками relay и `run-next`.

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -run '^TestTorScheduleProfile$' \
  ./internal/aprime/bootstrap/deliverydispatch
~~~

Для Go нужен подготовленный `GOMODCACHE`. Живой запуск расписания через
Tor имеет статус `NOT RUN`.

## Запуск и остановка

Из корня проекта запустите обе службы с уникальным именем проекта Compose
для этой пары. Используйте тот же env-файл для просмотра журналов и остановки.

~~~sh
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery \
  up -d --no-build --pull never
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery logs --tail 100
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery down
~~~

Каждая служба начинает сразу и отсчитывает свой интервал после выхода worker.
Интервалы задаются длительностями от `1s`, по умолчанию `2s`. Запуски в
пределах одной службы идут последовательно. Поле `Policy` в конфигурации
worker по-прежнему ограничивает ожидание, а подписанное окно события
остаётся 30 секунд. При выборе интервала и бюджета учитывайте время этого окна.

В журнале `schedule-started` отмечает запуск, `schedule-exited` содержит
код выхода worker. Пустая очередь, отказ или потеря ответа могут дать
ненулевой код. Следующий вызов начинает новое чтение с существующими
правилами claim и повтора. При остановке Docker планировщик передаёт TERM
активному worker и ждёт его выхода. Docker применяет `restart: unless-stopped`
к самому планировщику.
