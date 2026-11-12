# Общий каталог publisher и I2P feed

На подконтрольном хосте целевого I2P-роутера разместите одноразовый
publisher и HTTPS-feed. Publisher использует scoped mTLS для доступа
к тому же OperationStore, из которого relay читает завершённые jobs.
Профиль рассчитан на существующий частный маршрут к этой БД.
Заполните числовые endpoints, доступные каждому процессу, и
сверьте идентичность OperationStore и SnapshotID. Feed слушает
`127.0.0.1:8444`. [Серверный туннель i2pd](../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf)
на этом же хосте ведёт к feed. Kubernetes API сохраняет свой туннель
на `127.0.0.1:8443`.

[Compose профиль](publication-compose.yaml) · [Env-шаблон](publication.env.example) ·
[Publisher](publish-until.json.example) · [Feed](feed.json.example)

| Роль | Точка монтирования | Доступ |
| --- | --- | --- |
| Publisher | `/state` | Общий каталог публикации, RW |
| Feed | `/state` | Тот же каталог публикации, RO |
| Publisher | `/publisher` | Собственная конфигурация, root, baseline/delegation, mTLS к БД, RO |
| Feed | `/feed` | Собственная конфигурация и TLS сервера, RO |

Оба процесса работают с одним непривилегированным UID/GID владельца
каталога. Файловый адаптер проверяет владельца и права `0700` на
каталог и `0600` на `lock` и `head.json`. Compose монтирует каталог
целиком. Привязка одного файла `head.json` удержала бы старый inode
после замены. Права feed на запись ограничивает read-only bind.
Приватные каталоги монтируются только соответствующему процессу.

## Подготовка каталога

Для нового потока используйте точные байты публичного `head.json`,
подготовленного оператором из проверенной исходной регистрации
`outcome_attestation`. Это полный публичный bundle, содержащий
`State`, `Anchor` и Base64 `Envelope` с исходным подписанным
состоянием. Пример сборки начального bundle есть в
[фикстуре публикации](../../../../conformance/podtruststate/check.py).
SnapshotID сверяется с обеими конфигурациями и исходным floor.
При восстановлении сверяйте уже сохранённую голову и исходную
регистрацию до открытия доставки.

Заполните абсолютные пути `PUBLICATION_DIR` и `ENROLLED_HEAD`.
Следующий блок выполняется от UID владельца для **нового** каталога
до запуска процессов. Родительский каталог уже должен существовать.
Если каталог уже подготовлен, сверяйте и сохраняйте его содержимое.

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

В `publication.env` укажите `APRIME_I2P_PUBLICATION` равным этому
каталогу и задайте реальные приватные пути, UID/GID и тег образов.
Скопируйте оба JSON-шаблона в их отдельные каталоги под именами
`publish-until.json` и `feed.json`. Подставьте реальные регистрационные
значения, даты, пины и сертификаты. Синтетический SnapshotID в примере
совпадает с примерами relay и run-next. Для рабочего прогона во всех
четырёх конфигурациях используйте один реальный SnapshotID.

Feed принимает только mTLS читателя, закреплённого по
`TLS.ClientSPKIDigest`. Закрепите в `follow.json` полный публичный
Destination feed, его CA и server SPKI, отдельный сертификат клиента
и его DER digest. Детали в [настройке доставки I2P](../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.md#доставка-снимка-доверия-v2-через-i2p).

## Сверка туннеля и TLS-пинов

На целевом роутере подключите секцию `aprime-i2p-outcome-feed` как
отдельный серверный туннель. Выделите для него собственный
`aprime-i2p-feed-destination.dat`. Для Kubernetes API используется
`aprime-lab-destination.dat`. i2pd передаёт TCP-поток в
`127.0.0.1:8444`, а mTLS завершается в `aprime-trust-state-serve`.
Логический порт HTTPS-авторитета в конфигурации feed — `443`.

Из каждой фактически выбранной идентичности i2pd экспортируйте
публичный Destination в отдельный файл с одной строкой полного
канонического I2P Base64. Сверьте связь экспортов с ключами секций
туннелей у оператора роутера. Приватные файлы `.dat` и TLS-ключи
хранятся отдельно от этих экспортов и материалов проверки. Из
Destination feed выводится его имя `.b32.i2p`, которое должно быть
точным DNS SAN серверного сертификата, `ServerName` в `feed.json`
и `Fetch.Feed.I2P.TLS.ServerName` в `follow.json`.

Перед запуском выполните офлайн-сверку на установленном Python и
OpenSSL 3. `FEED_CONFIG` и `FOLLOW_CONFIG` указывают на заполненные
конфигурации, `FEED_DESTINATION` и `WORKLOAD_DESTINATION` — на
публичные экспорты feed и Kubernetes. В `FEED_PUBLIC_TLS` и
`READER_PUBLIC_TLS` поместите только публичные сертификаты и CA
под именами соответствующих файлов из `/feed`. При отличиях от
шаблонов укажите `--tunnel` и `--workload-tunnel` с фактическими
файлами конфигурации i2pd.

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

Проверка сверяет разные Destination, обе TLS-цепочки, пин server
SPKI в `run-next` и пин reader SPKI в feed. Она также сравнивает
DER-дайджест сертификата читателя, дайджест байтов CA в `run-next`,
дайджест маршрута SAM и SnapshotID. При несовпадении код возврата
ненулевой. Связь экспорта с приватным `.dat` подтверждает оператор.
Загрузка туннеля в i2pd и запрос через живую сеть имеют статус
`NOT RUN`.

## Будущий запуск

Используйте два локальных образа из одной ревизии. Опциональная группа
`publication` в существующей сборке выбирает только эти образы.

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
~~~

На целевом хосте `PUBLICATION_ENV` указывает на заполненный env.
Обычный `up` поднимает только feed. Publisher входит в профиль
`publish` и вызывается явно для подтверждённой ревизии outbox.
Проверяйте readiness feed до выпуска отзыва.

~~~sh
profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

Publisher устанавливает `head.json` через временный файл на той же
файловой системе, fsync, rename и fsync каталога. Уже открытое чтение
получает прежние целые байты, новое открытие получает целую новую
версию. При повторе того же события сверяются точные байты и
сохраняются исходные времена. Relay допускает только завершённый
отчёт publisher. Окно отсчитывается от `IssuedAt` исходного события
до исключительного `NotAfter = IssuedAt + 30s`. Feed может читать
исторический файл после срока. `run-next` и adoption отклоняют
просроченный pin до записи floor/checkpoint.

Офлайн проверены модель Compose без Engine, замена под открытым
читателем, подписание в конце окна, точный повтор и отказ на границе
истечения. Синтетические сертификаты, пины и отказы проверяются
в [офлайн-приёмке](../../../../handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md#офлайн-проверка-перед-запуском).
Сборка образов Docker и живой I2P-прогон имеют статус `NOT RUN`.
