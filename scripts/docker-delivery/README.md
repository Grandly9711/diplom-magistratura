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
