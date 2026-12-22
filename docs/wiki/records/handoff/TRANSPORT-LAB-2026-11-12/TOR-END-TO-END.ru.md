# Сквозная приёмка A′ через Tor exit

<details>
<summary>На других языках</summary>

**Русский** · [English](TOR-END-TO-END.en.md) · [简体中文](TOR-END-TO-END.zh-CN.md)

</details>

<a id="сквозная-приёмка-a-через-tor-exit"></a>

Сценарий для отдельного учебного контура после переустановки. Базовая ревизия реализации `e9c4a172`. Живые этапы имеют статус `NOT RUN`. Проверяемый профиль — `tor_exit_tls`. Один Create через proxy v3 связывается с независимым Witness и v2 outcome. После отзыва ключа тот же outcome проверяется повторно с новым доверенным контрольная точка.

<a id="подготовка-после-переустановки"></a>

## Подготовка после переустановки

1. Восстановить Git из [комплекта переноса](MIGRATION.ru.md). Сверить `SHA256SUMS`, `HEAD.txt` и refs. В рабочей [миграции 007](../../../../../sql/operationstore/007_plan_admission.sql) условие сравнивает тип JSON с `'object'`. Архивный контрольный diff с повреждённым условием остаётся отдельным воспроизводителем.
2. Подготовить [Whonix-Gateway и Workstation](DEPLOY.ru.md#tor-на-whonix). Lab использует одну внутреннюю NIC. На Gateway выделить числовой SOCKS5 listener `10.152.152.10:9153` для Lab. Адаптер посылает `05 01 00` и ожидает `05 00`. Проверить ACL для точного адреса Lab и выключить прозрачный TCP/DNS. Выполнить [T0 и ISO](ACCEPTANCE.ru.md) до выдачи разрешений. На хосте заблокировать прямой путь к обоим публичным origins и к контрольным адресам IPv4/IPv6.
3. Зарегистрировать два разных HTTPS origin под контролем владельца стенда. Первый ведёт к узкому mTLS-входу реального одноразового Kubernetes и связывается с зарегистрированной идентичностью кластера, пространство имён, ServiceAccount и точными разрешёнными маршрутами. У Create и Observe разные клиентские удостоверения и полномочия. Второй origin ведёт к только для чтения mTLS feed. Использовать отдельные имена, TLS-пины и сертификат читателя. Сырые API Kubernetes, БД, KMS и управление остаются закрытыми. TLS-проба на контролируемом HTTPS-сервисе и запросы к реальному Kubernetes фиксируются отдельно.
4. Разместить authority endpoints на явно назначенных частных адресах или loopback внутри Lab, с отдельными LOGIN и pinned mTLS. Publisher и relay должны достичь одного OperationStore по своим scoped подключениям. Для publisher на узле feed заранее подтвердить этот частный маршрут в пределах существующей изоляции. Записать его в схему стенда и проверить вместе с остальными связями до Create. При отсутствии маршрута живую цепочку оставить `NOT RUN`. Разрешённые обращения к БД, head, floor и KMS учитывать отдельно от SOCKS-потоков к двум origins. Сохранить отдельный учёт kubelet и registry по [матрице](ACCEPTANCE.ru.md#kubernetes-registry-и-результаты).
5. На новой тестовой БД применить по порядку [OperationStore 001–035](../../../../../sql/operationstore). До 015 подготовить роли и схемы 001/003 из [Dispatch Gate](../../../../../sql/dispatchgate). Поднять отдельные [Руководитель политики](../../../../../sql/policyhead/001_current_capsule.sql), [Власть Dispatch](../../../../../sql/dispatchfence), [якорь](../../../../../sql/dispatchanchor/README.md), [реестр непрерывности](../../../../../sql/dispatchcontinuity/README.md) и [этаж 001 - 004](../../../../../sql/checkpointfloor). Для восстановления существующего контура следовать [порядку переноса](MIGRATION.ru.md). Сверить квитанцию непрерывности, инкарнации, исходные floor и точные байты контрольная точка до запуска. Использовать отдельные учебные scope, ключи и регистрации, включая активные Outcome и Witness baseline, `outcome_attestation` stream, publisher job и delivery регистрация. Справочники структуры входов — [фикстура Исполнитель v2](../../../../../conformance/executorv2kind/check.py), [регистрация publisher](../../../../../conformance/truststatejob/README.md) и [регистрация relay и consumer](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.md).
6. На подконтрольном узле подготовить [Tor-профиль публикации](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.md). Publisher монтирует общий каталог для записи, feed читает его через только для чтения bind. Сверить `StreamID`, точный HTTPS-авторитет и SPKI выделенного читателя. Проверить [TCP-проброс 443 → 8444 и TLS-пины](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.md#tcp-проброс-и-сверка-пинов). Поднять feed и ingress до выдачи коротких разрешений. `PUBLICATION_ENV` указывает на env целевого узла.
7. Подготовить и запустить в Lab [Tor-расписание](../../../../../scripts/docker-delivery/README.md#пара-для-tor-lab). `DELIVERY_ENV` указывает на заполненный env-файл, образы подготовлены по инструкции расписания. Сверить service/incarnation/checkpoint/enrollment и SnapshotID. Исходный пустой цикл не продвигает floor и контрольная точка. Держать исходную регистрацию и активные сроки достаточными для всех команд, включая повторную проверку после отзыва.

~~~sh
delivery_compose=scripts/docker-delivery/compose.yaml
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" config
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" up -d --no-build --pull never
~~~

<a id="1-авторизация-и-create-через-proxy-v3"></a>

## 1. Авторизация и Create через proxy v3

1. Удержать точные CI context, intent revision, имя, image дайджест и подписанную release authorization для `tor_exit_tls`. Подписанная `aprime-platform-qualification/v1` связывает цель с UID кластера, пространство имён и ServiceAccount, CA/SPKI и `spec.target.endpointDigest`. План использует `aprime/deployment-template-bytes/v2`. Подтвердить отсутствие Deployment по отдельному Observe-only доступу через закреплённый SOCKS. После release/admission создать план, выдать сессии, seal plan и связать наблюдение 404 с точным планом и Attempt. Получить подтверждённый Guard Allow. Использовать scoped роли и актуальный policy head pin.
2. Для работник выдать `issue_admitted_session`, передав в `config_digest` дайджест workload-маршрута. Это `sha256:<hex>` от UTF-8 строки `"aprime/tor-exit-route/v1\n" + Endpoint + "\n" + SOCKSAddress`. Координатор вызывает `pipeline_api.pin_tor_dispatch_session(session_id, credential_digest, route_digest)` из [032](../../../../../sql/operationstore/032_tor_exit_dispatch.sql). Дайджест удостоверения считается от DER листового сертификата Create. В доверенном `aprime-dispatch-proxy/v3` сверить `Executor.Session.Profile`, `Executor.Session.EndpointDigest`, `Executor.Kubernetes.Endpoint`, `SOCKSAddress`, TLS CA/имя/SPKI, независимый head и continuity регистрация.
3. Выделить `fund_dispatch_budget`, выполнить `reserve_admitted_dispatch` под работник и подготовить точный request из подтверждённого результата и удержанных входов. Если marker ещё не записан, `MarkerVersion` задаётся по текущей версии для commit внутри proxy. При уже записанном marker использовать подтверждённый MarkerID и `MarkerVersion=0`. Зарегистрировать Work в Dispatch Authority по независимо удержанному request и сверить `Work` в proxy v3, якорь и реестр до вызова. Команда `describe-work` выводит материал регистрации. Форма входа и фиксация marker показаны в [Прокси фикстуре](../../../../../conformance/dispatchrestore/check.py).
4. Выполнить один вызов под ролью proxy. Сопоставить marker в OperationStore до сетевого I/O с Use в Dispatch Authority, записанным после TLS и повторной проверки полномочий перед POST.

~~~sh
aprime-dispatch-proxy run proxy.json dispatch-request.json
~~~

Критерий — код 0, `UseCommitted=true`, `Response.StatusCode=201`, один независимый Use и один точный POST в журнале цели. Зафиксировать UID созданного Deployment, идентичность клиента и точный дайджест Work/команды. В Lab ожидается один SOCKS CONNECT с доменным именем и портом origin, затем TLS 1.3 на том же потоке. Внешняя цель видит Tor exit. При неопределённом ответе сохранить marker, Use и журналы, перейти к reconciliation и исключить повтор по старому Work.

<a id="2-независимый-witness-и-terminal"></a>

## 2. Независимый Witness и terminal

1. Дождаться Ready на квалифицированном узле и перевести Attempt в `verifying` через `pipeline_api.step_admitted_attempt` с актуальной версией. Зарегистрировать scoped LOGIN Witness для `observer` и `pod_principals` с отдельным ключом подписи. Для этого LOGIN выдать отдельную `issue_admitted_session` с теми же intent и revision. `config_digest` равен `sha256:<hex>` от `"aprime/tor-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`. `credentialDigest` вычисляется от DER leaf только для чтения клиента.
2. Контроллер выдаёт challenge через `pipeline_api.issue_tor_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`. [033](../../../../../sql/operationstore/033_tor_pod_observation.sql) вводит маршрут, [035](../../../../../sql/operationstore/035_i2p_pod_observation.sql) сохраняет Tor entry point. Окно сессии покрывает challenge с TTL до 60 секунд. В `aprime-pod-process/v1` закрепить выданные `Kubernetes.ObserveSession.ID`, `Digest` и `CredentialDigest`, тот же workload origin/SOCKS и отдельное Observe mTLS. В `pod-retained.json` сохранить проверяемые Work, node, head и qualification. Собрать и независимо проверить ответ до следующего раунда. `POD_REQUEST_ID` — вызов UUID.

~~~sh
aprime-pod-witness witness.json pod-retained.json "$POD_REQUEST_ID"
aprime-pod-inspect inspector.json pod-retained.json
~~~

3. Сопоставить точные DSSE-байты с `read_current_pod_observation(AttemptID)`. Под scoped selector собрать `selection-request.json` со стабильным `SelectionID` и `Conditions` из `load_pod_selection(AttemptID)`. финализатор использует тот же SelectionID, стабильный `CommandID`, удержанные `Context, PlanID, PlanDigest` и условия из `load_pod_finalization(AttemptID, SelectionID).Live.Conditions`.

~~~sh
aprime-pod-select selector.json pod-retained.json selection-request.json
aprime-pod-selection-read selector.json "$SELECTION_ID"
aprime-pod-finalize finalizer.json pod-retained.json finalization-request.json
~~~

Критерий — один answered раунд, восемь учтённых GET через восемь свежих SOCKS/TLS-соединений и отдельный клиент, одна принятая DSSE-подпись. Проверить UID цепочки Deployment → ReplicaSet → Pod, повторное чтение того же Deployment, image дайджест и `DesiredState=fields_match`. финализатор подтверждает `State=succeeded` и версии Attempt/Operation, история эффекта остаётся `unknown`, ресурс `unbound`. Сохранить `VerificationID`, `SelectionID`, финализация `CommandID` и дедлайн `Record.Binding.ValidUntil`.

<a id="3-фиксация-payload-kms-и-независимый-v2-consumer"></a>

## 3. Фиксация payload, KMS и независимый v2 consumer

Удержать `aprime-outcome-authority/v2` для точного scope, выделенного root, P-256 SPKI и immutable KMS key version. Использовать раздельные scoped credentials freeze и signer и только токен нужной версии KMS. SecurityOperator выделяет бюджет через `pipeline_api.fund_pod_outcome_signing(AttemptID, rounds)`. Запросы freeze и sign используют один `Outcome` и разные стабильные `CommandID`. `Outcome.FinalizationID` — `CommandID` финализации, `AttemptVersion` — её `Version`, `OperationVersion` — её одноимённое поле. `Context, PlanID, PlanDigest` берутся из удержанных CI/plan.

~~~sh
aprime-pod-outcome-freeze freeze.json pod-retained.json freeze-request.json
aprime-pod-outcome-read outcome-reader.json "$ATTEMPT_ID"
aprime-pod-outcome-sign sign.json pod-retained.json sign-request.json > sign-result.json
python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["Envelope"], validate=True))' \
  < sign-result.json > outcome-envelope.json
aprime-pod-outcome-verify offline-consumer.json expected.json outcome-envelope.json
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

Сверить `Frozen.Payload` с декодированным DSSE `payload`, сохранить `PayloadDigest`, `SigningInputDigest` и `EnvelopeDigest`. Для новой подписи ожидается один GET метаданных immutable key и один POST Sign после подтверждённого marker. Сопоставить KMS audit с этим Attempt. При неопределённом результате сверить `aprime-pod-attestation-read` и KMS audit перед дальнейшим решением.

В подписанном v2 payload проверить `tor_exit_tls` и `target.endpointDigest` Kubernetes из Witness и qualification. Consumer собирает `expected.json` независимо из CI/plan, удержанного Pod и terminal версий. `current-consumer.json` и `Fetch.Consumer` в `follow.json` указывают на одну инкарнацию floor, тот же регистрация, baseline, head и физический каталог контрольная точка с путями своей среды. Офлайн ожидаются код 0, `CISuccess=true` и `CurrentTrust=false` при явно заданном `Trust.AsOf`. Current проверка возвращает код 0, `Outcome.CISuccess=true`, `Outcome.CurrentTrust=true` и подтверждённый контрольная точка. Записать `Outcome.ValidUntil` и исходную пару floor/checkpoint **после** успешной current-проверки. Все роли используют разные удостоверения в соответствии с [контрактом consumer](../../../../../conformance/podoutcomeverify/README.md).

<a id="4-отзыв-подтверждённая-публикация-и-доставка"></a>

## 4. Отзыв, подтверждённая публикация и доставка

1. Сразу после положительного current-решения SecurityOperator фиксирует подписанный `revoked` через `pipeline_api.set_pod_outcome_authority(expected_revision, doc, envelope, root_digest)`. Использовать предыдущую ревизию authority для CAS, тот же scope, ключ и root, новую ревизию и больший epoch. В outbox и job должны появиться тот же source revision и отдельная ревизия потока. `EVENT_REVISION` взять из `Event.Revision` job status для подготовленного SnapshotID. Сверить `Event.Source.Revision` с квитанцией отзыва. Заранее подготовить `publish-until.json` с этим anchor, root, baseline, delegation и `OutputDirectory` общего каталога. Publisher работает на узле feed в исходном 30-секундном окне `Event.IssuedAt ≤ время < Event.NotAfter`.

~~~sh
publication_compose=scripts/docker-delivery/profiles/tor/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_compose" run --rm --no-deps publisher \
  status /publisher/publish-until.json
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_compose" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

2. В Lab наблюдать штатные запуски `aprime-pod-trust-state-delivery-relay relay.json` и `aprime-pod-trust-state-delivery-job run-next follow.json outcome_attestation` по расписанию. Relay ставит только подтверждённый `completed` publisher report. Сверить `Pin` по SnapshotID, revision, epoch, envelope дайджест и исходному окну. `run-next` подтверждает claim, открывает SOCKS на закреплённый **кормить** origin и делает один `GET /v1/trust-state/<SnapshotID>`. Сохранить исходный дайджест **рабочая нагрузка** в подписанном scope. Feed route дайджест и TLS-пины защищают получение и удерживаются отдельно от workload. Отчёт `completed` должен появиться в исходном окне и совпасть с одной записью floor CAS и локальным контрольная точка. Сверить `Result.Sequence` с предыдущим sequence + 1, `Result.Digest` с floor, точные байты deny envelope с publisher, Witness снимок с прежней головой. Время окна не продлевается перезапуском.

~~~sh
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" logs --no-color relay consumer
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" \
  exec -T consumer /worker status /config.json outcome_attestation "$EVENT_REVISION"
~~~

3. С теми же `expected.json`, `outcome-envelope.json` и `current-consumer.json` повторить `verify`. Использовать тот же контрольная точка, который обслуживает `run-next`. Вызов должен закончиться кодом 1 и пустым stdout до ранее сохранённого `Outcome.ValidUntil`, с действующими исходными сроками, тем же доступным head и floor. Сверить подлинный `revoked` снимок на диске и удостовериться, что отказ сохраняет новую пару floor/checkpoint. Если исходное окно доказательства уже закончилось, записать результат доставки отдельно и оставить причинную проверку отказа по отзыву неподтверждённой. Для нового опыта подготовить свежий учебный scope и новый ключ. При необходимости историческая офлайн-проверка использует исходный `AsOf` и удержанные исходные снимки.

~~~sh
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

<a id="отрицательные-контроли-и-журнал"></a>

## Отрицательные контроли и журнал

Контроли выполняются на собственных целях с отдельными Work, challenge или потоком по [матрице наблюдений](ACCEPTANCE.ru.md).

| Контроль | Критерий отказа |
| --- | --- |
| Guard, чужие profile/session/target или недоступная continuity | Ноль неавторизованных POST. При отказе до независимого Use журнал Use сохраняется. Сопоставить сохранённые локальные marker и стадию отказа. |
| SOCKS отказал, неверны TLS CA/имя/SPKI или origin отдаёт redirect | Трасса процесса содержит только разрешённую попытку к SOCKS. Ноль прямого TCP, DNS и обращений к перенаправленной цели. На этапе TLS-отказа ноль принятых HTTP-запросов. Один уже отправленный POST остаётся учтённым. |
| Чужая Observe-сессия или TLS Witness | Ноль принятых Witness-подписей для этого challenge. Списания соответствуют фактической стадии. |
| Подменены expected profile/target или байты envelope | Независимый verifier выдаёт код 1 и пустой stdout. Сохранить исходный положительный контроль для тех же удержанных входов. |
| Publisher report отсутствует или его окно истекло | Нет постановки для этой ревизии и продвижения floor. Сверить отдельно файл, подтверждённый report и очередь. |
| SOCKS feed отказал, подменены pin маршрута или TLS feed | Для отдельной новой публикации работник отказывает, чтений feed и adoption нет. Ноль прямого TCP/DNS. Floor sequence/digest и байты контрольная точка совпадают с состоянием непосредственно перед попыткой. |
| Повтор завершённой доставки или возврат старого контрольная точка | Повтор не получает новый claim. В отдельной копии старый контрольная точка не проходит current-проверку с сохранённым внешним floor. Явный `recover` отдельной ролью возвращает точную голову и сохраняет отказ по отзыву. |

Для каждого опыта сохранить `run_id`, ревизию, версии компонентов, UTC, exit code, санитизированные stdout/stderr, ID, дайджест и квитанции. Сопоставить трассу dial/резолвера в Lab, внешний захват Gateway, Tor exit и журналы обоих HTTPS origins. Учесть DNS на авторитетной точке для свежего имени, ожидаемые сокеты внутренних authorities и трафик узла отдельно. Приложить точные подписанные outcome и снимок, floor и контрольные суммы контрольная точка до/после, затем составить `SHA256SUMS`. Приватные ключи и необработанные чувствительные трассы хранятся отдельно. [Снять стенд](DEPLOY.ru.md) и записать результат очистки. Для живого PASS нужны все четыре этапа, наблюдаемый отказ по отзыву и обязательные отрицательные контроли.

<a id="офлайн-проверка-перед-запуском"></a>

## Офлайн-проверка перед запуском

Из корня репозитория, с уже подготовленными Go, кешем модулей, Python и Compose, запустить тесты и статический рендеринг.

~~~sh
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -race -count=1 \
  -run '^(TestV2TransportBootstrap|TestTorCaptureRejectsForeignRouteAndCredentials|TestTorExitTransportThroughPEP|TestTorPodReaderFixedChargedGETs|TestPodOutcomeExactFrozenBytesAndReplay|TestPodConsumerIndependentExpectedRefusals|TestTorOutcomePublicationRelayAndRunNext|TestTorScheduleProfile|TestTorPublicationProfile|TestPodPublicationSharedHeadAndWindow)$' \
  ./internal/aprime/bootstrap/executor ./internal/aprime/adapters/kubemutate \
  ./internal/aprime/adapters/kubeobserve ./conformance/podobservation \
  ./internal/aprime/bootstrap/deliverydispatch ./conformance/truststatepublish &&
python3 -I -B conformance/deliveryschedule/check-config.py
~~~

Проверки Create и Observe используют синтетические SOCKS/mTLS. Bootstrap отдельно проверяет конфигурации до подключения к БД. Отдельный Tor delivery-тест проверяет положительный v2 outcome, подписанную публикацию, relay и `run-next` с локальным SOCKS, штатным mTLS feed, моделями очереди и floor, файловым контрольная точка и отказом того же outcome после отзыва. В контролях SOCKS, SPKI и route pin сохраняется контрольная точка, прямых подключений и DNS нет. Профиль публикации проверяет RO mount feed, атомарную смену головы и отказ на исходной границе 30 секунд. Compose рендерится при отсутствующем сокете Engine. [Офлайн-проверка TCP-проброса](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.md#офлайн-проверка) использует временные loopback-порты. Живой доступ через Tor exit, реальный PostgreSQL/Kubernetes/KMS и тайминги расписания под нагрузкой остаются `NOT RUN`.

[Исходный документ](../../../../../handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.md)
