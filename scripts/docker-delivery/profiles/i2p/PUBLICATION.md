# Общий каталог publisher и I2P feed

<details>
<summary>На других языках</summary>

**Русский** · [English](PUBLICATION.en.md) · [简体中文](PUBLICATION.zh-CN.md)

</details>

<a id="общий-каталог-publisher-и-i2p-feed"></a>

На подконтрольном хосте целевого I2P-роутера разместите одноразовый publisher и HTTPS-feed. Publisher использует scoped mTLS для доступа к тому же OperationStore, из которого relay читает завершённые jobs. Профиль рассчитан на существующий частный маршрут к этой БД. Заполните числовые endpoints, доступные каждому процессу, и сверьте идентичность OperationStore и SnapshotID. Feed слушает `127.0.0.1:8444`. [Серверный туннель i2pd](../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf) на этом же хосте ведёт к feed. Kubernetes API сохраняет свой туннель на `127.0.0.1:8443`.

[Compose профиль](publication-compose.yaml) · [Env-шаблон](publication.env.example) · [Издатель](publish-until.json.example) · [кормить](feed.json.example)

| Роль | Точка монтирования | Доступ |
| --- | --- | --- |
| Издатель | `/state` | Общий каталог публикации, RW |
| кормить | `/state` | Тот же каталог публикации, RO |
| Издатель | `/publisher` | Собственная конфигурация, root, baseline/delegation, mTLS к БД, RO |
| кормить | `/feed` | Собственная конфигурация и TLS сервера, RO |

Оба процесса работают с одним непривилегированным UID/GID владельца каталога. Файловый адаптер проверяет владельца и права `0700` на каталог и `0600` на `lock` и `head.json`. Compose монтирует каталог целиком. Привязка одного файла `head.json` удержала бы старый inode после замены. Права feed на запись ограничивает только для чтения bind. Приватные каталоги монтируются только соответствующему процессу.

<a id="подготовка-каталога"></a>

## Подготовка каталога

Для нового потока используйте точные байты публичного `head.json`, подготовленного оператором из проверенной исходной регистрации `outcome_attestation`. Это полный публичный bundle, содержащий `State`, `Anchor` и Base64 `Envelope` с исходным подписанным состоянием. Пример сборки начального bundle есть в [фикстуре публикации](../../../../conformance/podtruststate/check.py). SnapshotID сверяется с обеими конфигурациями и исходным floor. При восстановлении сверяйте уже сохранённую голову и исходную регистрацию до открытия доставки.

Заполните абсолютные пути `PUBLICATION_DIR` и `ENROLLED_HEAD`. Следующий блок выполняется от UID владельца для **нового** каталога до запуска процессов. Родительский каталог уже должен существовать. Если каталог уже подготовлен, сверяйте и сохраняйте его содержимое.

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

В `publication.env` укажите `APRIME_I2P_PUBLICATION` равным этому каталогу и задайте реальные приватные пути, UID/GID и тег образов. Подготовьте `publish-until.json` в каталоге publisher с регистрацией и сертификатами доступа к OperationStore. Для `feed.json` и `follow.json` используйте заполнение ниже. Для рабочего прогона publisher, feed, relay и run-next используют один реальный SnapshotID.

<a id="сверка-туннеля-и-tls-пинов"></a>

## Сверка туннеля и TLS-пинов

На целевом роутере подключите секцию `aprime-i2p-outcome-feed` как отдельный серверный туннель. Выделите для него собственный `aprime-i2p-feed-destination.dat`. Для Kubernetes API используется `aprime-lab-destination.dat`. i2pd передаёт TCP-поток в `127.0.0.1:8444`, а mTLS завершается в `aprime-trust-state-serve`. Логический порт HTTPS-авторитета в конфигурации feed — `443`.

Из каждой фактически выбранной идентичности i2pd экспортируйте публичный Destination в отдельный файл с одной строкой полного канонического I2P Base64. Сверьте связь экспортов с ключами секций туннелей у оператора роутера. Приватные файлы `.dat` и TLS-ключи хранятся отдельно от этих экспортов и материалов проверки. Из Destination feed выводится его имя `.b32.i2p`, которое должно быть точным DNS SAN серверного сертификата, `ServerName` в `feed.json` и `Fetch.Feed.I2P.TLS.ServerName` в `follow.json`.

Для генерации и сверки используются установленные Python и OpenSSL 3. `FEED_DESTINATION` и `WORKLOAD_DESTINATION` указывают на публичные экспорты feed и Kubernetes. В `FEED_PUBLIC_TLS` и `READER_PUBLIC_TLS` поместите публичные сертификаты и CA под именами соответствующих файлов из `/feed`. По умолчанию это `server.pem` с CA читателя на стороне feed и `reader.pem` с CA сервера на стороне run-next. Передайте фактические конфигурации i2pd через `--tunnel` и `--workload-tunnel`, если они отличаются от шаблонов.

<a id="заполнение-feedjson-и-followjson"></a>

### Заполнение feed.json и follow.json

`FEED_BASE` указывает на `feed.json.example` или подготовленный шаблон feed. В `FOLLOW_BASE` заранее задайте независимую конфигурацию `Fetch.Consumer` из регистрации `outcome_attestation`, числовой `Fetch.Feed.I2P.SAMAddress` и пути TLS. `OUTPUT_DIR` — новый подкаталог существующего каталога подготовки.

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_BASE" --follow "$FOLLOW_BASE" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS" \
  --output-dir "$OUTPUT_DIR"
~~~

Команда записывает в новый каталог `feed.json` и `follow.json`. Она заполняет Destination, TLS-имя, оба SPKI-пина, DER-дайджест читателя, дайджест файла CA и дайджест маршрута SAM. `StreamID` в feed берётся из `Fetch.Consumer.Verification.Trust.Outcome.State.SnapshotID` в `FOLLOW_BASE`. Настройки floor, контрольная точка и корней доверия сохраняются из той же регистрации. Проверяются обе цепочки mTLS и точный SAN сервера. Команда читает публичные файлы и сохраняет заданные в шаблонах пути к приватным ключам.

Используйте файлы из каталога подготовки после кода возврата 0. Команда защищает исходные файлы и существующий каталог от перезаписи. Для подготовки новой пары укажите новый `OUTPUT_DIR`.

<a id="проверка-перед-запуском"></a>

### Проверка перед запуском

`FEED_CONFIG` и `FOLLOW_CONFIG` указывают на сгенерированную пару или на конфигурации, подготовленные вручную. Офлайн-сверку можно выполнить повторно перед переносом на целевой роутер и в Lab. На целевом хосте разместите `feed.json` в каталоге `APRIME_I2P_FEED` рядом с серверными TLS-файлами. В Lab укажите путь к `follow.json` в `APRIME_CONSUMER_CONFIG` и проверьте права чтения для UID каждой роли.

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

Проверка сверяет разные Destination, обе TLS-цепочки, пин server SPKI в `run-next` и пин reader SPKI в feed. Она также сравнивает DER-дайджест сертификата читателя, дайджест байтов CA в `run-next`, дайджест маршрута SAM и SnapshotID. При несовпадении код возврата ненулевой. Связь экспорта с приватным `.dat` подтверждает оператор. Загрузка туннеля в i2pd и запрос через живую сеть имеют статус `NOT RUN`.

<a id="будущий-запуск"></a>

## Будущий запуск

Используйте два локальных образа из одной ревизии. Опциональная группа `publication` в существующей сборке выбирает только эти образы.

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
~~~

На целевом хосте `PUBLICATION_ENV` указывает на заполненный env. Обычный `up` поднимает только feed. Publisher входит в профиль `publish` и вызывается явно для подтверждённой ревизии outbox. Проверяйте readiness feed до выпуска отзыва.

~~~sh
profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

Publisher устанавливает `head.json` через временный файл на той же файловой системе, fsync, rename и fsync каталога. Уже открытое чтение получает прежние целые байты, новое открытие получает целую новую версию. При повторе того же события сверяются точные байты и сохраняются исходные времена. Relay допускает только завершённый отчёт publisher. Окно отсчитывается от `IssuedAt` исходного события до исключительного `NotAfter = IssuedAt + 30s`. Feed может читать исторический файл после срока. `run-next` и adoption отклоняют просроченный pin до записи floor/checkpoint.

Офлайн проверены модель Compose без Engine, замена под открытым читателем, подписание в конце окна, точный повтор и отказ на границе истечения. Сгенерированная пара проверяется штатным Go-кодом через локальные SAM и mTLS до подтверждённой доставки `run-next` в [офлайн-приёмке](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.ru.md#офлайн-проверка-перед-запуском). Сборка образов Docker и живой I2P-прогон имеют статус `NOT RUN`.
