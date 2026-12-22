# Общий каталог publisher и Tor feed

<details>
<summary>На других языках</summary>

**Русский** · [English](PUBLICATION.en.md) · [简体中文](PUBLICATION.zh-CN.md)

</details>

<a id="общий-каталог-publisher-и-tor-feed"></a>

Разместите publisher и feed на подконтрольном HTTPS-узле Tor-стенда. Publisher использует отдельный mTLS LOGIN к тому же OperationStore, из которого relay читает подтверждённые публикации. Выберите частный маршрут к БД до запуска. Feed обслуживает один публичный HTTPS origin, заданный в `Fetch.Feed.Tor.Endpoint` у `run-next`.

[составлять](publication-compose.yaml) · [Энв](publication.env.example) · [Издатель](publish-until.json.example) · [кормить](feed.json.example) · [Доставка из Tor Lab](follow.json.example)

| Роль | Монтирование | Доступ |
| --- | --- | --- |
| Издатель | `/state` | Общий публичный каталог, RW |
| кормить | `/state` | Тот же каталог, RO |
| Издатель | `/publisher` | Конфигурация, root, baseline, delegation и mTLS к БД, RO |
| кормить | `/feed` | Конфигурация, mTLS сервера и CA читателя, RO |

Оба процесса работают от непривилегированного UID/GID владельца каталога. Файловый адаптер требует права `0700` на каталог и `0600` на `lock` и `head.json`. В env задайте три отдельные абсолютные директории без вложенности и без общих ссылок. В `/state` помещайте только публичный bundle и lock. У feed один RO bind на весь каталог. Он открывает `head.json` для каждого чтения и видит новый inode после установки publisher.

<a id="подготовка-каталога"></a>

## Подготовка каталога

Для нового потока возьмите точные байты исходной зарегистрированной головы `outcome_attestation`, содержащей `State`, `Anchor` и Base64 `Envelope`. Сверьте подписанный baseline, SnapshotID, scope, root и исходные floor/checkpoint. Пример структуры начального bundle есть в [фикстуре публикации](../../../../conformance/podtruststate/check.py). При переносе существующего потока используйте сохранённую голову и [порядок восстановления](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.ru.md).

Выполните от UID владельца для нового каталога. `PUBLICATION_DIR` и `ENROLLED_HEAD` — абсолютные пути. Родительский каталог уже существует. При существующем каталоге `mkdir` завершит подготовку ошибкой.

~~~sh
(
  set -eu
  umask 077
  test -s "$ENROLLED_HEAD"
  mkdir -m 0700 -- "$PUBLICATION_DIR"
  install -m 0600 -- /dev/null "$PUBLICATION_DIR/lock"
  install -m 0600 -- "$ENROLLED_HEAD" "$PUBLICATION_DIR/.head-seed"
  mv -T -- "$PUBLICATION_DIR/.head-seed" "$PUBLICATION_DIR/head.json"
  cmp -- "$ENROLLED_HEAD" "$PUBLICATION_DIR/head.json"
  sync -f "$PUBLICATION_DIR"
)
~~~

В заполненном `publication.env` укажите `APRIME_TOR_PUBLICATION` равным этому каталогу. Из JSON-шаблонов подготовьте `publish-until.json` и `feed.json`. Замените синтетические регистрации и пины реальными. `StreamID`, publisher anchor, relay и consumer используют один SnapshotID. Feed слушает `127.0.0.1:8444` на целевом хосте. `AuthorityPort=443` и `ServerName` задают публичный HTTPS-авторитет. Закрепите SPKI отдельного reader leaf в `TLS.ClientSPKIDigest` и заполните [пины Tor feed](../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.md#доставка-снимка-доверия-v2-через-tor) в `follow.json`.

<a id="tcp-проброс-и-сверка-пинов"></a>

## TCP-проброс и сверка пинов

[гнездо](aprime-tor-feed.socket) принимает TCP на выделенном IPv4 и порту 443. [Услуги](aprime-tor-feed.service) передаёт байты в `127.0.0.1:8444`. TLS 1.3 и проверка клиентского сертификата происходят в feed. Прокси получает сокет и loopback-адрес, работает с динамическим UID и не получает TLS-ключей. Feed видит loopback адрес прокси. Адрес Tor exit фиксируется на границе 443.

Используйте отдельное DNS-имя feed и выделенный IPv4 listener на 443. Оставьте доступным только этот вход к feed. Если внешний IPv4 находится за NAT, привяжите socket к соответствующему адресу целевого хоста. Фактический адрес подставьте в копию socket вместо `192.0.2.44`. Сверьте отсутствие конфликта с Kubernetes origin, действующих IPv6-публикаций для feed и внешнего доступа к 8444.

До запуска сверьте публичные TLS-файлы. `FEED_PUBLIC_TLS` содержит сертификат сервера и CA читателя. `READER_PUBLIC_TLS` содержит сертификат читателя и CA сервера. Имена файлов берутся из соответствующих JSON. `WORKLOAD_ORIGIN` задаётся по независимо удержанной квалификации Kubernetes. Проверка открывает только публичные файлы и использует штатные загрузчики feed/run-next.

~~~sh
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go run -mod=readonly -buildvcs=false ./conformance/toracceptance \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --workload-origin "$WORKLOAD_ORIGIN" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

Проверка сверяет отдельное имя, порт 443, loopback backend и SnapshotID. Она проверяет цепочки с явными CA, сроки, EKU, точный DNS SAN, два SPKI-пина, дайджест DER читателя, байты CA и RouteDigest. Ключевые пары проверяются загрузчиками при запуске. Фактические DNS и внешняя доступность проверяются на новом стенде.

<a id="запуск-после-переустановки"></a>

## Запуск после переустановки

Соберите локальные образы `publisher` и `feed` из одной ревизии заранее. `IMAGE_TAG` совпадает с `APRIME_TOR_PUBLICATION_TAG`. `PUBLICATION_ENV` указывает на заполненный env. Поднимите только feed до тестового отзыва и проверьте точную опубликованную голову через запланированный mTLS-маршрут.

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
profile=scripts/docker-delivery/profiles/tor/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" config
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
~~~

На целевом Debian после сверки адреса подготовьте оба unit-файла в `UNIT_DIR` с исходными именами. Проверьте и подключите socket после готовности feed. Остановка проброса выполняется через `systemctl disable --now aprime-tor-feed.socket` и `systemctl stop aprime-tor-feed.service`.

~~~sh
systemd-analyze --recursive-errors=no verify \
  "$UNIT_DIR/aprime-tor-feed.socket" "$UNIT_DIR/aprime-tor-feed.service"
sudo install -m 0644 -- "$UNIT_DIR/aprime-tor-feed.socket" "$UNIT_DIR/aprime-tor-feed.service" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aprime-tor-feed.socket
~~~

После тестового отзыва используйте исходный `Event.Revision` как `EVENT_REVISION`. Запуск publisher по этой ревизии должен успеть в исходное окно. Подробный порядок — в [сценарии Tor](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.ru.md#4-отзыв-подтверждённая-публикация-и-доставка).

~~~sh
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

Publisher пишет временный файл в том же каталоге, синхронизирует его, делает rename и синхронизирует каталог. Уже открытый дескриптор сохраняет целую старую голову. Новое открытие видит целую новую. Окно привязано к `IssuedAt` исходного события, `NotAfter = IssuedAt + 30s` исключается. Точный повтор на файловом уровне сохраняет байты, inode и исходные времена. Relay переносит pin подтверждённого отчёта. Feed может отдавать исторические байты после истечения окна. `run-next` и adoption сверяют исходный pin, включая время до записи floor/checkpoint.

<a id="офлайн-проверка"></a>

## Офлайн-проверка

Запустите из корня с установленными Go, Python, Compose и systemd на Debian и с готовым кешем модулей. Compose проверяет монтирования без сокета Engine. Тест передаёт существующему `systemd-socket-proxyd` временный loopback-сокет через механизм socket activation.

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py &&
systemd-analyze --recursive-errors=no verify \
  scripts/docker-delivery/profiles/tor/aprime-tor-feed.socket \
  scripts/docker-delivery/profiles/tor/aprime-tor-feed.service &&
APRIME_TOR_TEST_SOCKET_PROXY=/usr/lib/systemd/systemd-socket-proxyd \
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -race -count=1 \
  -run '^(TestTorFeedPublicPins|TestTorPublicationProfile|TestPodPublicationSharedHeadAndWindow|TestTorOutcomePublicationRelayAndRunNext)$' \
  ./internal/aprime/bootstrap/deliverydispatch ./conformance/truststatepublish \
  ./conformance/toracceptance ./conformance/podobservation
~~~

Проверки используют штатные Go-загрузчики, настоящую подпись и файловый адаптер. Тест чтения держит открытый дескриптор через rename, проверяет точный повтор и отказ на границе срока. Tor-тест публикует на 29-й секунде по модельным часам, читает через локальный SOCKS/mTLS и доводит время до `NotAfter` перед adoption. С пробросом проверяются правильная пара mTLS и отказы при чужих SPKI сервера и читателя. Ожидаются отказ доставки, один завершённый GET и неизменные floor/checkpoint. Публичный listener 443, запуск Docker и живой Tor имеют статус `NOT RUN`.
