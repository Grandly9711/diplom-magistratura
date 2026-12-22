# Сквозная приёмка A′ через нативный I2P

<details>
<summary>На других языках</summary>

**Русский** · [English](I2P-END-TO-END.en.md) · [简体中文](I2P-END-TO-END.zh-CN.md)

</details>

<a id="сквозная-приёмка-a-через-нативный-i2p"></a>

Сценарий для отдельного учебного контура после переустановки. Базовая ревизия реализации `bf27554a`. Живые шаги ниже имеют статус `NOT RUN`. Для offline preflight используется [проверка на синтетических peers](#офлайн-проверка-перед-запуском).

Проверяемая цепочка проходит от одобренного Create через proxy v3 до подписанного Pod-наблюдения и независимой проверки v2 outcome. Затем SecurityOperator отзывает тестовый outcome key. `relay` переносит pin подтверждённого снимка отзыва, `run-next` получает сам снимок через отдельный I2P feed, и consumer проверяет тот же outcome ещё раз.

<a id="подготовка-после-переустановки"></a>

## Подготовка после переустановки

1. Восстановить репозиторий из [комплекта переноса](MIGRATION.ru.md), сверить `HEAD.txt`, refs и `SHA256SUMS`. В рабочей миграции [007](../../../../../sql/operationstore/007_plan_admission.sql) ожидается `jsonb_typeof(doc)<>'object'`. Контрольный патч из комплекта используется в отдельной копии для воспроизведения отказа.
2. Подготовить отдельную [пару Lab/Gateway](DEPLOY.ru.md) и подконтрольный узел-цель. Сверить образы, NIC, маршруты, IPv4/IPv6-ограждение, часы и контрольные точки наблюдения [I0, I1 и ISO](ACCEPTANCE.ru.md). Для каждого опыта записать уникальный `run_id`, точную ревизию, Kubernetes/CNI/runtime, версии Go, Docker, Compose, PostgreSQL, KMS и i2pd. Синтетические роли, данные, ключи и test пространство имён изолированы от восстановленного рабочего контура.
3. Подготовить две полные публичные I2P Destination. Первая ведёт к узкой mTLS-точке тестового Kubernetes с закрытым API и отдельными Create/Observe identities. Вторая ведёт к только для чтения `aprime-trust-state-serve`. Для каждого Destination сверить TLS-имя `.b32.i2p`, CA, SPKI и дайджест полного SAM-маршрута. TLS ingress цели связывается с фактическим API, Kubernetes audit и UID кластера. В журнале фиксировать клиентскую идентичность и разрешённый путь.
4. На целевом хосте подготовить [общий каталог публикации](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.md). Publisher пишет его, feed читает тот же каталог через только для чтения bind. Поднять feed и сверить публичную голову до начала 30-секундного окна. Использовать отдельный Destination feed с backend на loopback
   8444. Publisher подключается по scoped mTLS к исходному OperationStore.
5. Сверить доступность локальных PostgreSQL и KMS конечная точка с их разрешённых процессов по явно заданным mTLS адресам. Разместить эти подключения в частном контуре. Из Lab во внешнюю сеть для I2P-части виден только SAM к Gateway. Управляющие порты, Docker socket, DB и прямой Kubernetes конечная точка не публикуются в сеть Lab. Пины маршрутов Kubernetes и feed относятся к разным целям.

На новой учебной БД применять миграции [OperationStore 001–035](../../../../../sql/operationstore) по порядку и сверить владельцев, роли и OID. Для `aprime_gate` подготовить [роли и схемы 001/003](../../../../../sql/dispatchgate) до применения `OperationStore 015`. В независимых БД нужны [Руководитель политики](../../../../../sql/policyhead/001_current_capsule.sql), [Власть Dispatch](../../../../../sql/dispatchfence), [якорь](../../../../../sql/dispatchanchor/README.md), [реестр непрерывности](../../../../../sql/dispatchcontinuity/README.md) и [этаж 001 - 004](../../../../../sql/checkpointfloor). Для восстановления существующих БД использовать `MIGRATION.md` с ограждением старого источника, проверкой квитанции реестра и текущего floor/checkpoint. Несовпадение инкарнации, sequence/digest или неподтверждённая непрерывность оставляют затронутый процесс закрытым. Операторские шаги приёмки выполняются на отдельных учебных scope. Live тестовые данные для [Тип v2](../../../../../conformance/executorv2kind/check.py) и [доставки](../../../../../conformance/deliverydispatch/check.py) служат справочником по регистрациям и формату входов. Их штатный прямой запуск измеряет другой маршрут.

<a id="подготовить-до-выдачи-коротких-разрешений"></a>

### Подготовить до выдачи коротких разрешений

| Участник | Независимый вход и полномочия |
| --- | --- |
| Release/Intake/Guard и координатор | Подписанная release authorization для точных CI context, intent revision, имени, образа, дайджест и `i2p_destination_tls`. Подписанная `aprime-platform-qualification/v1` для Executor v2 с реальным namespace/SA UID, API CA/SPKI и I2P route дайджест. Подготовить профиль, sealed plan, budgets, отдельные LOGIN и head pin. |
| Прокси v3 | Доверенный `proxy.json` и независимо удержанный `dispatch-request.json`. Отдельный Create-only mTLS client, scoped работник, policy head, Dispatch Authority, якорь и реестр. Все три независимых проверки готовы до первого разрешённого Create. |
| Witness и контроллер | Отдельный только для чтения Kubernetes client для восьми запросов, отдельный scoped LOGIN/OID Witness и ключ подписи, public-only инспектор и отдельные полномочия для selection/finalization. Удержать `pod-retained.json` из доверенных Work, node, head и qualification. |
| Freeze, signer и SecurityOperator | Делегирование `aprime-outcome-authority/v2`, выделенный root, scope и один зафиксированный P-256 SPKI/immutable KMS key version. Freeze и signer используют собственные scoped SQL/Head credentials. Signer получает только токен нужной версии. До опыта подготовить штатный способ подписать и применить тестовый отзыв. |
| Издатель, реле, потребитель | До отзыва зарегистрировать активные Outcome и Witness baseline, `outcome_attestation` stream и job, раздельные Publisher/relay-reader/enqueuer/worker/recovery LOGIN/OID. Consumer получает public-only roots, независимый head и floor. Relay и работник связываются одним SnapshotID и теми же floor service/incarnation/checkpoint/enrollment. |

[Привязки I2P](A-PRIME.ru.md#транспорт-i2p_destination_tls) · [Регистрация публикации](../../../../../conformance/truststatejob/README.md) · [Доставка и Docker-конфигурация](../../../../../scripts/docker-delivery/README.md#пара-для-i2p-lab).

<a id="1-create-через-proxy-v3"></a>

## 1. Create через proxy v3

1. Оператор проверяет отсутствие цели отдельным Observe с ответом 404, отсутствие прежних Create/Use для новой Work, и фиксирует исходные floor/checkpoint. Сначала получить положительный SAM STREAM/TLS контроль на точной цели из Lab. HELLO SAM служит отдельной проверкой доступности.
2. С действующими release/qualification пройти admission и подготовить план, выдать работник-сессию через `issue_admitted_session`, записать preflight отсутствия цели, seal plan и получить подтверждённый Guard Allow для Attempt. Координатор закрепляет сессию через `pin_i2p_dispatch_session` по [034](A-PRIME.ru.md#executor-v2-и-dispatch-proxy-для-i2p) и выделяет бюджет до reserve/commit dispatch. В доверенной конфигурации `aprime-dispatch-proxy/v3` сверить `Executor.Session.Profile`, `Session.EndpointDigest`, SAM, TLS-имя, CredentialDigest, точный Work и scoped continuity регистрация.
3. Под ролью proxy в изолированном контуре выполнить один вызов. Здесь и далее имена файлов обозначают подготовленные входы конкретной роли. Вывод и код выхода сохраняются отдельно для каждого вызова.

~~~sh
aprime-dispatch-proxy run proxy.json dispatch-request.json
~~~

Критерий положительного опыта — код 0, `UseCommitted=true`, HTTP 201, один независимый Use для точного Work/command дайджест и один POST Create в журнале цели. Сопоставить audit UID созданного Deployment, mTLS клиента и точную цель с Work. Зафиксировать primary marker до Kubernetes I/O и независимый Use после TLS и проверки полномочий перед POST. Отдельно записать попытки подключения A′ и нативный трафик роутера. Отказ proxy может содержать JSON с нулевой квитанцией. При потерянном ответе сверить ledger и независимый Use, затем перейти к предусмотренной reconciliation.

<a id="2-witness-selection-и-terminal"></a>

## 2. Witness, selection и terminal

1. Дождаться Ready на квалифицированном узле по операторскому наблюдению. После подтверждённого ответа scoped работник переводит Attempt в `verifying` через `pipeline_api.step_admitted_attempt` с актуальной версией. Подготовить отдельную Observe-сессию для того же intent/revision. Контроллер выдаёт раунд через `pipeline_api.issue_i2p_pod_observation` по [035](A-PRIME.ru.md#независимый-observationwitness-для-i2p). `ObserveSession` из выданного контекста закрепить в `witness.json`. Сессия покрывает окно challenge, а его TTL по 035 не превышает 60 секунд.
2. Собрать и проверить фактическое наблюдение до выдачи нового раунда. `POD_REQUEST_ID` — UUID выданного challenge. Контроллер считывает подтверждённую запись `read_current_pod_observation(AttemptID)` для сопоставления квитанции с точными DSSE-байтами и временем primary.

~~~sh
aprime-pod-witness witness.json pod-retained.json "$POD_REQUEST_ID"
aprime-pod-inspect inspector.json pod-retained.json
~~~

3. Под scoped selector получить актуальные `Conditions` из `load_pod_selection(AttemptID)` и сформировать `selection-request.json` со стабильным `SelectionID`. финализатор использует полученный SelectionID, условия из `load_pod_finalization(AttemptID, SelectionID).Live.Conditions`, стабильный `CommandID` и независимо удержанные `Context, PlanID, PlanDigest`.

~~~sh
aprime-pod-select selector.json pod-retained.json selection-request.json
aprime-pod-finalize finalizer.json pod-retained.json finalization-request.json
~~~

Критерий — один `answered` раунд с восьмью подтверждёнными списаниями, восемь GET с отдельным Observe client по свежим SAM/TLS-потокам, одна DSSE Witness подпись и `DesiredState=fields_match`. Проверить связь Deployment → ReplicaSet → Pod по UID, неизменность Deployment между чтениями, ожидаемый image дайджест и временное окно. финализатор возвращает `State=succeeded` и подтверждённую версию Attempt/Operation. История эффекта остаётся `unknown`, ресурс `unbound`. Сохранить `VerificationID`, `SelectionID` и `CommandID` финализация. Время `Record.Binding.ValidUntil` считать через `aprime-pod-selection-read`. После отказа или неопределённого COMMIT использовать соответствующий исторический read по ID и зафиксировать исход.

<a id="3-freeze-kms-и-независимая-проверка-v2"></a>

## 3. Freeze, KMS и независимая проверка v2

Сформировать запросы freeze и sign с одним `Outcome` и разными стабильными `CommandID`. `Outcome.FinalizationID` берётся из `CommandID` квитанции финализации, `AttemptVersion` из `Version`, `OperationVersion` из одноимённого поля. `Context, PlanID, PlanDigest` берутся из независимо удержанного CI/plan. SecurityOperator выделяет лимит через `fund_pod_outcome_signing(AttemptID, rounds)` один раз. Пройти freeze, sign и первую current-проверку до исходного дедлайна selected proof, с учётом expiry qualification, head, ключей и baseline снимок.

~~~sh
aprime-pod-outcome-freeze freeze.json pod-retained.json freeze-request.json
aprime-pod-outcome-read outcome-reader.json "$ATTEMPT_ID"
aprime-pod-outcome-sign sign.json pod-retained.json sign-request.json > sign-result.json
python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["Envelope"], validate=True))' \
  < sign-result.json > outcome-envelope.json
aprime-pod-outcome-verify offline-consumer.json expected.json outcome-envelope.json
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

Сверить байты `Frozen.Payload` с DSSE `payload` после Base64 decode. Сохранить `PayloadDigest`, `SigningInputDigest` и `EnvelopeDigest`, запись marker/charges и KMS audit. Для новой подписи ожидаются один GET метаданных immutable key и один POST Sign после marker COMMIT. Контекст и terminal в payload фиксируют `i2p_destination_tls`, а `target.endpointDigest` совпадает с маршрутом Witness и qualification. При неопределённом sign сверить `aprime-pod-attestation-read` и журнал KMS перед принятием дальнейшего решения.

`expected.json` собирает независимый consumer из удержанных CI/plan, `Pod` и подтверждённых terminal версий. Ожидания, root pins и время для офлайн-проверки выбираются вне envelope. Офлайн результат должен быть `CISuccess=true, CurrentTrust=false` при удержанном `Trust.AsOf`. Current результат должен быть `Outcome.CISuccess=true, CurrentTrust=true` с подтверждённым контрольная точка и свежим независимым head. Зафиксировать `Outcome.ValidUntil` и пару floor/checkpoint **после** current success. Их sequence/digest образуют исходную точку для следующего этапа. [Входы независимого consumer](../../../../../conformance/podoutcomeverify/README.md).

<a id="4-публикация-и-доставка-отзыва"></a>

## 4. Публикация и доставка отзыва

1. В Docker-хосте I2P Lab заполнить [профиль расписания](../../../../../scripts/docker-delivery/README.md#пара-для-i2p-lab) реальными регистрациями, локальными тегами образов и путями. Feed заранее читает публичную голову на своём Destination с `AuthorityPort=443` и отдельным reader mTLS. На целевом хосте сверить [серверный туннель и TLS-пины](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.md#сверка-туннеля-и-tls-пинов) с `run-next` до запуска feed. Оба планировщика запустить до этапа Create. Ожидание пустой очереди не должно продвигать floor/checkpoint.

~~~sh
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml config
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml up -d --no-build --pull never
~~~

2. Сразу после положительной current-проверки SecurityOperator применяет подписанную `revoked` версию через `pipeline_api.set_pod_outcome_authority` с предыдущей ревизией как CAS, тем же scope и ключом, новыми epoch и revision. Из `Event.Revision` в job status получить `EVENT_REVISION`. Запустить publisher по этому ID в пределах его исходного окна. Первые две команды Compose выполняются на целевом хосте с `PUBLICATION_ENV`, остальные — в Lab с `DELIVERY_ENV`.

~~~sh
publication_profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_profile" run --rm --no-deps publisher \
  status /publisher/publish-until.json
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml logs --no-color relay consumer
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml \
  exec -T consumer /worker status /config.json outcome_attestation "$EVENT_REVISION"
~~~

   Команды работник по расписанию — `aprime-pod-trust-state-delivery-relay relay.json` и `aprime-pod-trust-state-delivery-job run-next follow.json outcome_attestation`. Наблюдать один completed publisher report и одну неизменяемую постановку. `Pin` relay, очередь и claim совпадают по снимок, revision, epoch, envelope дайджест и времени. `run-next` выполняет GET только к закреплённому Destination feed и пути этого снимок. Доставленный подписанный снимок совпадает по дайджесту с publisher. Completed report и точные байты контрольная точка подтверждают продвижение независимого floor на один шаг от исходной точки этапа.
3. Повторить `aprime-pod-outcome-current verify` с **тем же** expected и outcome envelope. Ожидается код 1 и пустой stdout. Для причинной проверки отказа провести вызов до ранее зафиксированного `Outcome.ValidUntil`, при том же активном head, доступном floor и действующей инфраструктуре. Сопоставить отказ с уже сохранённым аутентифицированным отзывом и подтвердить, что отказ не продвинул floor. Если окно истекло, записать факт доставки отдельно, а опыт отказа именно вследствие отзыва оставить неподтверждённым. Новый опыт требует нового учебного запуска со свежими авторизациями и подходящими сроками.

<a id="отрицательные-контроли-и-фиксация-результата"></a>

## Отрицательные контроли и фиксация результата

| Контроль | Что сохранить для решения |
| --- | --- |
| Неподтверждённая непрерывность или недоступный SAM | Свежая Work для отдельной цели после положительной сетевой калибровки. При отказе continuity до независимого Use ожидаются ноль новых Use и Create. При отказе SAM нет POST и прямого fallback. Локальные маркеры могут сохраниться. Повтор по старой Work не используется. |
| Чужой TLS pin или Observe session | Развести preflight отказ до dial и отказ handshake по подконтрольной цели. Нет несанкционированного POST, при Observe нет принятой Witness подписи. Зарегистрированные списания отражают фактическую стадию отказа. |
| Чужой expected profile/target и изменённый envelope | Независимый verifier возвращает 1 и пустой stdout. Подписанный v2 outcome остаётся прежним для контроля с несовместимым expected. |
| Publisher report ещё отсутствует | Relay показывает pending/отказ, для ревизии нет enqueue и продвижения floor. Сверить отличия между установленным файлом, подтверждённым report и очередью. |
| Чужой pin либо повтор `run-next` | На отдельном учебном потоке несовпадение дайджеста или подписанного scope даёт отказ до floor CAS. Completed задание не получает повторный claim, счётчик и дайджест контрольная точка сохраняются. |
| Восстановлен старый локальный контрольная точка | На остановленном тестовом consumer восстановить ранее сохранённый файл только в отдельной копии. Сохранить независимый floor, `verify` отказывает. После отдельно авторизованного `recover` сверить точную новую голову и повторный отказ revoked outcome. |

Все сетевые контроли используют только собственные цели и исходную [матрицу наблюдений](ACCEPTANCE.ru.md). Для каждого шага записать `run_id`, роль, UTC-время, exit code, идентификаторы, sha256 и только санитизированный stdout/stderr. В пакет положить release и qualification pins, квитанции Use/Create, Witness DSSE, terminal/freeze/KMS квитанция, точные outcome и снимок отзыва, отчёты relay/worker и floor до/после. Проверить связность ID, времени и дайджестов, затем составить `SHA256SUMS`. Секреты, приватные ключи, полные конфигурации доступа и необработанные чувствительные трассы хранить отдельно. Завершить снятие стенда по [порядку удаления](DEPLOY.ru.md), зафиксировать cleanup и сохранность независимого floor, контрольная точка и исходных архивов. Положительный результат цепочки требует подтверждения всех четырёх живых этапов, наблюдаемого отказа по отзыву и обязательных контролей.

<a id="офлайн-проверка-перед-запуском"></a>

## Офлайн-проверка перед запуском

Запустить из корня Git на установленных Go, Python, OpenSSL 3 и Compose. Оба кеша должны уже существовать. `--output` задаёт новый каталог evidence.

~~~sh
python3 -I -B conformance/i2pacceptance/check-offline.py \
  --output "$OFFLINE_EVIDENCE" --module-cache "$GO_MODULE_CACHE" --build-cache "$GO_BUILD_CACHE"
~~~

Отчёт требует фактических PASS для выбранных пакетов и тестов. Он связывает синтетические release, SAM/TLS, Create и Observe, точные подписи v2, публикацию и доставку отзыва на моделях БД, реальный файловый контрольная точка, статический рендеринг Compose и сверку отдельного Destination и TLS-пинов туннеля feed на временных сертификатах. Сверка записывается в `feed-tunnel.log`. Затем обязательный этап `generated-config` открывает сгенерированные `feed.json` и `follow.json` тем же Go-кодом, который используют feed и `run-next`. Он сверяет SnapshotID, HTTPS-авторитет и локальный listener, собирает mTLS и закреплённый маршрут из временной PKI. Этап завершается до сетевых подключений. Отказ загрузки делает весь preflight красным. Лог этапа — `generated-config.log`.

Обязательные Go-сценарии повторно генерируют пару для уже занятого loopback-порта тестового SAM. Запись маршрута и TLS-пины загружаются из полученных JSON. SAM проверяет точные команды и Destination, затем передаёт mTLS-поток штатному HTTPS feed. Для локального feed выделяется временный порт, HTTPS-авторитет сохраняет порт 443. `run-next` использует штатный I2P-клиент, проверку подписанного снимка и реальный файловый контрольная точка. Очередь и независимый floor представлены тестовыми моделями.

Валидный снимок приводит к `completed` с одним продвижением floor и контрольная точка. Подписанный снимок с чужим маршрутом отклоняется после чтения. При отказе SAM и подменах TLS-пинов feed не читает снимок, adoption не начинается. Пин сервера меняется в `follow.json`, пин читателя — отдельно в `feed.json`. Для подмены серверного SPKI тест пересчитывает дайджест маршрута, чтобы SAM принял поток и отказ произошёл на mTLS. При замене только `Destination` в `follow.json` захват маршрута прекращается до SAM. В отдельном сценарии тест пересчитывает имя `.b32.i2p` и дайджест маршрута, после чего локальный SAM отклоняет `STREAM CONNECT` к чужому Destination. При подмене только `SAMAddress` в `follow.json` тест подставляет другой слушающий loopback-порт и сохраняет исходный `RouteDigest`. `run-next` отклоняет конфигурацию до подключения к любому из двух адресов SAM.

При подмене `TLS.ServerName` в `follow.json` тест берёт имя `.b32.i2p` другого Destination и пересчитывает `RouteDigest` по подставленному имени. Исходный Destination остаётся в `follow.json`. `run-next` сверяет имя с хешем этого Destination и отклоняет маршрут до SAM.

Отдельный сценарий заменяет только `RouteDigest` в `follow.json` другим значением SHA-256 в допустимом формате. `run-next` отклоняет несовпадение на этапе захвата маршрута. Тест проверяет нулевое число подключений к SAM, DNS-запросов и прямых TCP-подключений, а также отсутствие чтения feed и adoption. Floor модели совпадает с исходным, контрольная точка совпадает побайтно.

Две отдельные подмены меняют TLS-файлы на стороне читателя при исходном `follow.json`. Файл CA получает дополнительный валидный корень, сохраняя доверие к feed. Перевыпуск сертификата читателя меняет DER и сохраняет прежние ключ и CA. Несовпадение `CADigest` или `CredentialDigest` останавливает `run-next` до SAM и чтения feed. Ещё два сценария используют исходные TLS-файлы и подменяют по одному полю в `follow.json`. Один меняет только `CADigest`, второй — только `CredentialDigest`. В обоих случаях `run-next` отклоняет захват маршрута до SAM.

Сценарий подмены ключа читателя использует исходный сертификат и другой валидный приватный ключ из временной PKI. `run-next` отклоняет несовпадение ключа с сертификатом до SAM, чтения feed и adoption.

Сценарий истечения срока сертификата читателя сохраняет исходные сертификаты, ключи и пины. Часы TLS-проверки на feed установлены на секунду после NotAfter сертификата читателя, пока его CA действителен. Захват маршрута и SAM проходят. Feed отклоняет mTLS до чтения снимка, adoption не начинается, задание получает attention_required.

В сценарии истечения срока сертификата feed используется просроченный листовой сертификат с теми же CA, DNS SAN и ключом. Пины в сгенерированной паре остаются прежними. OpenSSL проверяет сертификат внутри его прежнего окна действия. В тесте SAM принимает сессию и Destination, а TLS-клиент отклоняет просроченный сертификат по текущему времени до чтения снимка и adoption. Задание получает attention_required.

При истечении срока CA feed предъявляет обычный действующий leaf с исходным SPKI. Временный follow.json закрепляет дайджест именно просроченного CA. OpenSSL проверяет эту цепочку на момент, когда оба сертификата действовали. При текущем времени захват маршрута и SAM проходят, а TLS-клиент отклоняет цепочку до чтения снимка и adoption. Задание получает attention_required.

При истечении срока CA читателя меняется только доверенный корень клиентской цепочки на feed. Читатель предъявляет действующий лист, его DER и SPKI совпадают с пинами сгенерированной пары. OpenSSL проверяет цепочку в прежнем окне действия CA. Захват маршрута и SAM проходят, а feed отклоняет цепочку на mTLS до чтения снимка и adoption. Задание получает attention_required.

Для проверки начала действия сертификата читателя часы TLS-проверки на feed установлены на секунду до NotBefore листа. CA в этот момент действует, исходные сертификаты, ключи и пины совпадают. Захват маршрута и SAM проходят. Feed отклоняет цепочку на mTLS до чтения снимка и adoption, задание получает attention_required.

Для проверки NotBefore сертификата feed предъявляет лист с будущим началом действия и исходными CA, DNS SAN и ключом. Пины остаются прежними. OpenSSL проверяет цепочку на границе NotBefore. При текущем времени SAM принимает маршрут, а TLS-клиент отклоняет сертификат до чтения и adoption. Задание получает attention_required.

Для проверки NotBefore CA feed предъявляет исходный действующий лист. Временный follow.json закрепляет байты CA с будущим NotBefore и исходный SPKI листа. OpenSSL проверяет цепочку на границе NotBefore CA. При текущем времени SAM принимает маршрут, а TLS-клиент отклоняет цепочку до чтения и adoption. Задание получает attention_required.

Для проверки NotBefore CA читателя feed загружает доверенный корень с будущим началом действия. Читатель предъявляет исходный действующий лист с совпадающими DER и SPKI. OpenSSL проверяет цепочку на границе NotBefore CA. При текущем времени SAM принимает маршрут, а feed отклоняет цепочку на mTLS до чтения и adoption. Задание получает attention_required.

Для проверки EKU читателя выпускается действующий сертификат с serverAuth при исходных CA и ключе. Временный follow.json закрепляет DER этого листа, пин SPKI читателя совпадает. Захват маршрута требует clientAuth и отклоняет сертификат до SAM, чтения feed и adoption. Задание получает attention_required.

Для проверки EKU feed предъявляет действующий сертификат с clientAuth при исходных CA, ключе и DNS SAN. OpenSSL подтверждает цепочку для clientAuth и точное имя. Захват маршрута и SAM проходят при совпадающих пинах. TLS-клиент требует serverAuth и отклоняет сертификат до чтения feed и adoption. Задание получает attention_required.

Трассировка всего вызова проверяет отсутствие DNS-запросов и прямых TCP-подключений. В каждом сценарии отказа сверяются прежние floor и точные байты контрольная точка. Результаты записываются в `go.jsonl`, временная PKI удаляется после прогона.

Остальные Go-тесты используют локальные тестовые peers. Compose обращается только к отсутствующему сокету. Критерии реального I2P uplink, Kubernetes, SQL, KMS и Docker-расписания проверяются в отдельном будущем живом прогоне.

[Исходный документ](../../../../../handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md)
