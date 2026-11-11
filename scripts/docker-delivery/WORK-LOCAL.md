# Локальный рабочий контур доставки v2

Контур `aprime-delivery-work` обслуживает один отдельно зарегистрированный
поток `observation_witness`. OperationStore, независимый floor и loopback
mTLS-feed работают в отдельных контейнерах. Compose запускает relay и
consumer с интервалом 2 секунды после выхода worker.

## Развёртывание

При первом запуске `work-local.py init` использует существующий реальный
A′ fixture для регистрации начальных подписанных входов. Временные kind
и OpenBao нужны во время этой регистрации. После неё остаются два
PostgreSQL, feed, relay и consumer. Повторный `init` для существующего
каталога отказывает, сохраняя ранее зарегистрированное состояние.

Команда использует локальные образы из [профиля Compose](README.md) и
подготовленные инструменты qualification. Укажите существующие пути к
кешированным kind, kubectl, манифесту и OCI-образам.

~~~sh
python3 -I -B scripts/docker-delivery/work-local.py init \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --kind-subnet 172.30.227.0/24
~~~

Созданный `tmp/delivery-work/delivery.env` содержит локальные пути и тег
`d4aa3ed5`. В каталоге `tmp/delivery-work` раздельно хранятся две
PGDATA, checkpoint, конфигурации и сертификаты. Этот каталог предназначен
для сохранения состояния между запусками. Relay имеет TLS-доступ к
источнику и очереди, consumer — к feed и своему floor. Приватный ключ
публикации доступен отдельной одноразовой команде publisher. Срок
локальных TLS-сертификатов и регистрации корня Witness составляет
до семи дней. Каждое подписанное событие сохраняет окно в 30 секунд.

## Состояние и перезапуск

~~~sh
docker compose --env-file tmp/delivery-work/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-delivery-work ps
docker compose --env-file tmp/delivery-work/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-delivery-work logs --tail 80
~~~

Для остановки расписания используйте `docker compose stop` с теми же
аргументами. Для запуска расписания используйте `up -d --no-build --pull never`.
Существующие базы и feed после ручной остановки можно запустить командой
`docker start aprime-delivery-work-operationstore aprime-delivery-work-floor aprime-delivery-work-feed`.
PostgreSQL хранит конфигурацию и серверные TLS-файлы вместе с данными.

## Проверка доставки

~~~sh
python3 -I -B scripts/docker-delivery/work-local.py verify
~~~

Проверка создаёт два события для свежего локального ключа Witness,
публикует их штатным publisher и ждёт подтверждения от работающих
relay и consumer. Между событиями она перезапускает только три службы
этого контура и сверяет сохранённое состояние floor. В отчёте приводятся
ревизии, дайджесты и последовательности checkpoint. Проверка выполняется
по явному запуску. Расписание только доставляет уже опубликованные события.
