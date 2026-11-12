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
публикации доступен отдельной одноразовой команде publisher. При
первичной регистрации срок TLS-сертификатов и корня Witness составляет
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

## Защищённый Create через proxy

Для рабочего Create в проекте Docker Compose `aprime-delivery-work`
добавляется отдельный локальный scope. Он включает собственные OperationStore,
policy head и Dispatch Authority в трёх PostgreSQL и Kubernetes в постоянном
kind. Текущий OperationStore публикации, независимый floor и checkpoint
используются для проверки сохранности контура. Состояние Create хранится в
`tmp/dispatch-work`. Каждая PostgreSQL получает собственные PGDATA и TLS.
Данные kind в `/var` подключены из `tmp/dispatch-work/kind-data`
на разделе проекта.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py init \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI"
~~~

`init` использует кешированные образы и реальные admission, Guard и Executor v2.
Операторский bootstrap регистрирует один локальный выпуск для
`test-ns/test-app`. Proxy выполняет Create после подтверждения независимого
COMMIT. При проверке отдельный Observe credential читает UID из Kubernetes,
а аудит связывает его с единственным Create. Повтор того же задания обязан
завершиться без второго POST.

Proxy запускается одноразовым заданием в [Compose-профиле](dispatch-compose.yaml).
Четыре внутренние сети подключают его к зарегистрированным PostgreSQL и
Kubernetes. Файлы клиента, читателя policy head, клиента Dispatch Authority
и текущей работы подключаются только для чтения. Административный kubeconfig,
PGDATA и подписывающие ключи хранятся отдельно у локального оператора.
Контейнеры хранилищ и kind сохраняют данные между перезапусками. Контейнер
задания завершается и сохраняет код выхода в Docker.

После независимого одобрения новой работы оператор регистрирует её в
Dispatch Authority и помещает `proxy.json`, `request.json` и `capsule.json`
в `tmp/dispatch-work/work/<WorkID>`. В `Executor.Policy.PolicyFile` укажите
`/work/capsule.json`. Запуск использует сохранённые пины контейнеров, маршрута
и образа.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py run <WorkID>
~~~

Команда проверки читает сохранённый Create, действующий Deployment,
три хранилища и floor с checkpoint. Она проверяет исходный UID,
локальный consume и внешнее разрешение, а также установленный
Docker-профиль. Для этой проверки нужен операторский kubeconfig
из регистрации scope.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py verify --kubectl "$APRIME_KUBECTL"
~~~

Долговременные сертификаты локального scope выдаются на 30 дней.
Время Guard, release authorization, квалификации и policy capsule
проверяется на каждую работу по действующим правилам v2. Планировщик
ротации доставки обслуживает свой набор TLS. Продление сертификатов
Create scope остаётся операторской процедурой. Если первый запуск
прервался после подготовки задания, `attempt.json` помогает сверить
маркер и внешнее разрешение до решения о дальнейшем действии.

### Переход действующего Create на v2

Команда использует текущий OperationStore, policy head, Dispatch Authority
и kind. Она добавляет отдельную PostgreSQL якоря со своим PGDATA, CA, LOGIN
и внутренней сетью. Прежний Create и Deployment сохраняются. Для нового
задания в том же namespace выделены отдельные lane и точная цель
`test-ns/test-app-anchor`. Прежний mutator отзывается в Kubernetes, а
исходная отметка его журнала сохраняется в остановленном scope якоря.

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-anchor-local.py \
  --kubectl "$APRIME_KUBECTL" --anchor-subnet 172.30.239.0/24 \
  --output tmp/dispatch-anchor-rollout
~~~

Proxy v2 получает отдельный read-only mount `/anchor` в дополнении
[Compose](dispatch-anchor-compose.yaml). После положительного Create
и проверки повтора `dispatch-local.py run` выбирает закреплённый профиль v2.
`dispatch-local.py verify` сверяет также независимый якорь.
Флаг `verify --legacy` читает исходную запись Create и прежний Deployment.

Переход сохраняет `anchor-transition.json` в каталоге оператора.
После начала запуска при неизвестном результате сначала сверяют именно
его WorkID, SQL Use и Kubernetes audit. Этот журнал исключает
автоматический запуск ещё одной работы в неопределённом состоянии.

[Профиль защиты журнала](../../sql/dispatchanchor/README.md) ·
[Развёртывание и восстановление Dispatch Authority](../../sql/dispatchfence/README.md)

### Переход действующего Create на v3

Оператор регистрирует фактическую инкарнацию прежнего якоря в отдельном
PostgreSQL-реестре непрерывности. Реестр использует собственные PGDATA,
CA, scoped mTLS LOGIN и внутреннюю сеть Docker без опубликованного порта.
Proxy подключает только файлы своего LOGIN через read-only mount
`/continuity` из [Compose-профиля](dispatch-continuity-compose.yaml).

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-continuity-local.py \
  --kubectl "$APRIME_KUBECTL" --continuity-subnet 172.30.243.0/24 \
  --output tmp/dispatch-continuity-rollout
~~~

Команда удерживает блокировку отправки и сохраняет
`tmp/dispatch-work/continuity-transition.json`. Она применяет миграции
якоря и Dispatch Authority, проверяет отзыв старых SQL-вызовов и
останавливает scope прежнего Create. Для v3 выделены отдельные lane и
точная цель `test-ns/test-app-continuity`. Прежние Deployment сохраняются.
Действующий Kubernetes mutator и аудит переиспользуются без перезапуска
kind. Новый подписанный выпуск проходит Authorizer, Intake и Guard.

После HTTP 201, сверки реестра, аудита и независимого Observe и отказа
повторного запуска команда закрепляет `operator-v3.json`. С этого момента
`dispatch-local.py run` и `verify` используют v3. В период перехода штатный
`run` отказывает. Если ответ на отправку не подтверждён, оператор сверяет
сохранённый `AttemptedWork`, SQL Use и аудит перед продолжением.
`verify --anchor-v2` читает прежний anchored Create и его остановленный
scope, `verify --legacy` читает исходную запись. Обе проверки используют
живые Deployment и сохранённые факты журнала.

[Восстановление якоря и подтверждение непрерывности](../../sql/dispatchcontinuity/README.md)

### Восстановление рабочего реестра v3

При переносе реестра на новую PostgreSQL отдельный PGDATA и scoped TLS
клиенты закрепляются в операторской записи v3. Прежний контейнер
ограждается до подтверждения. Логическая копия сохраняет прежнюю запись
идентичности и отказывает Create до подтверждения по внешним квитанциям.
Операторская отметка `continuity-recovery-pending.json` закрывает
штатный запуск на время незавершённого перехода.

После подтверждения `verify` связывает исторический Create с его
исходными неизменёнными файлами и отдельно проверяет действующее
подтверждение реестра и текущий scoped LOGIN. Следующие задания
закрепляются за текущим TLS маршрутом из `operator-v3.json`.

[Процедура бэкапа и подтверждения](../../sql/dispatchcontinuity/README.md#бэкап-и-восстановление-самого-реестра)

### Плановый бэкап рабочего реестра

После установки миграций бэкапа запустите отдельный операторский
контейнер. Он выполняет текущий слот при старте и следующий слот
каждый день в 03:00 по Москве. После ошибки попытка повторяется
через 15 минут или в ближайший новый слот.

~~~sh
python3 -I -B scripts/docker-delivery/start-dispatch-continuity-backup-docker.py
docker logs --tail 10 aprime-delivery-work-dispatch-continuity-backup
~~~

Архивы хранятся в приватных каталогах
`tmp/dispatch-continuity-backups/scheduled/ГГГГ-ММ-ДД`. Плановый
запуск берёт те же блокировки dispatch и TLS-обслуживания. При открытом
восстановлении реестра или ротации проверка откладывает бэкап.
Перед записью успешного события она повторно читает квитанцию из
Dispatch Authority и сверяет SHA-256 опубликованного архива.
При повторном запуске в том же слоте квитанция для действующего
реестра позволяет использовать существующий архив. Попытка с архивом
без независимой квитанции создаёт новый каталог.

Служба запускается с существующим образом рабочего контура и
политикой Docker `unless-stopped`. Она работает без сети, с
read-only rootfs и монтированиями состояния. Запись на хост
разрешена в каталоге архивов и файлах двух общих блокировок.
Docker-сокет даёт службе полномочия доверенного локального оператора.
Календарь и TLS-обслуживание имеют разные контейнеры.

Для приостановки используйте
`docker stop aprime-delivery-work-dispatch-continuity-backup`.
Повторный вызов команды запуска проверит и возобновит этот контейнер.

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

## Ротация TLS и продление Witness

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py rotate --days 30
~~~

Команда выпускает в Docker новый CA и ключи для каждой из трёх
TLS-границ. У OperationStore отдельные сертификаты relay reader и
publisher, у floor отдельные сертификаты enqueuer и consumer writer,
у feed отдельный сертификат reader. Серверные SPKI и pin feed reader
обновляются вместе с соответствующими сертификатами. Срок по умолчанию
30 дней, аргумент задаёт целое число дней от 1 до 365.

Продлевается срок регистрации существующего корня Witness у publisher
и consumer. Ручная команда требует, чтобы новый срок был позже текущего.
Publisher v2 применяет настроенный срок при установке следующей ревизии
того же потока. Повтор той же ревизии требует точных прежних байтов.
Перед переключением сверяются локальный checkpoint и независимый floor.
После переключения проверяются те же байты, корень, делегирование и OID
ролей. При обновлении существующего контура требуется пересобрать
`tmp/delivery-work/bin/aprime-pod-trust-state-job` из актуальных исходников.

На время переключения планировщики и feed останавливаются. PostgreSQL
перечитывает TLS-настройки с теми же PGDATA. Compose пересоздаёт только
relay и consumer, чтобы смонтировать новые файлы конфигурации. Успех
требует чтения от обоих планировщиков, новых TLS-подключений четырёх
SQL-ролей и чтения feed с ожидаемым дайджестом. Отдельные подключения
проверяют отказ для прежних клиентских сертификатов.

Закрытые копии TLS-файлов и завершённые журналы хранятся в
`tmp/delivery-work/tls-rotations`. Ключи временных CA удаляются после
выпуска из изолированного каталога. При ошибке переключения команда
пытается завершить восстановление. Если процесс прерван и остался
`tls-rotation-pending.json`, восстановление запустит плановая проверка.
Его можно запустить и вручную.

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py recover
~~~

Восстановление возвращает прежнюю генерацию, пока её сертификаты и
регистрация действуют. По истечении срока оно применяет подготовленную
генерацию. Если и она истекла, команда выпускает новую цепочку на 30 дней
при ручном запуске или на срок плановой проверки. Прежний план сохраняется
рядом с новым. Результат фиксируется после новых mTLS-подключений и
побайтовой сверки floor с checkpoint. При отказе проб журнал остаётся
открытым. Ротация, восстановление и `work-local.py verify` используют одну
локальную блокировку обслуживания.

## Автоматическое обслуживание до истечения срока

У оператора локального Docker-контура доступна проверка с порогом
продления. Она читает действующие листовые сертификаты и CA обеих БД
из PGDATA, сертификаты и цепочки клиентов, TLS feed и срок регистрации
Witness. Решение принимается по самому раннему сроку.

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py check --days 30 --renew-before-days 7
~~~

При результате `current` конфигурации, контейнеры и состояние floor
остаются прежними. В последние семь дней проверка вызывает штатную
ротацию на 30 дней. Более поздний срок уже действующей регистрации
сохраняется. Если у текущего события ещё открыто окно и отсутствует
подтверждённая доставка, проверка выдаёт `deferred-live-delivery`.
Следующий запуск повторяет проверку. Незавершённое переключение сначала
восстанавливается по журналу.

Расписание выполняется в отдельном контейнере
`aprime-delivery-work-maintenance`. Он проверяет сроки при запуске и в
00:00, 06:00, 12:00 и 18:00 по московскому времени. Docker запускает
контейнер вместе с демоном по политике `unless-stopped`. Каждая проверка
ограничена четырьмя минутами, при сбое следующие календарные запуски
сохраняются. Обычная остановка даёт уже начатой проверке завершиться.

~~~sh
python3 -I -B scripts/docker-delivery/renewal-cron.py remove
python3 -I -B scripts/docker-delivery/start-renewal-docker.py
docker logs --tail 10 aprime-delivery-work-maintenance
~~~

Локальный Docker-сокет доступен контейнеру обслуживания как полномочие
оператора. Он позволяет выполнить ротацию и перезапуск служб. Контейнер
работает без сети, с read-only rootfs и защищённым от записи checkpoint.
PGDATA и приватный ключ подписи Witness закрыты пустыми монтированиями.
Relay и consumer продолжают использовать собственные узкие полномочия.

Чтобы приостановить проверки, используйте
`docker stop aprime-delivery-work-maintenance`. Для возобновления
запустите `start-renewal-docker.py` повторно. Docker хранит журнал
проверок с ограничением размера.
