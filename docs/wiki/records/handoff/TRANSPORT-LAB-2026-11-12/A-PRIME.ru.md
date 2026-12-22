# Транспорт A′ на проверенной ревизии

<details>
<summary>На других языках</summary>

**Русский** · [English](A-PRIME.en.md) · [简体中文](A-PRIME.zh-CN.md)

</details>

<a id="транспорт-a-на-проверенной-ревизии"></a>

Таблица ниже фиксирует исходную инвентаризацию. Текущая конфигурация приведена в разделах по каждому транспорту.

Инвентаризация выполнена по Git `def539d0e35ec9b869e93cf4eb949cab514df071`. Локальная работа и материалы переноса учитываются по отдельной инструкции. Сетевые проверки этого этапа имеют статус `NOT RUN`.

| Профиль | Планирование и проверка claims | Фактическая отправка и чтение | Статус стенда |
| --- | --- | --- | --- |
| `direct_mtls` | Допустимый профиль плана, SQL admission и release authorization. | Рабочий защищённый Create через proxy v3 и отдельный Observe. Предыдущая приёмка прошла в другом Docker-контуре. | Базовый контроль. Новый прогон `NOT RUN`. |
| `tor_exit_tls` | Распознаётся в плане, SQL admission и release authorization. | SOCKS-адаптер и защищённый срез Executor/Observe `NOT IMPLEMENTED`. | Выбран для проекта. Сквозной прогон `NOT RUN`. |
| `tor_onion_mtls` | Распознаётся в плане, SQL admission и release authorization. | Onion-адаптер и защищённый срез Executor/Observe `NOT IMPLEMENTED`. | Резервный выбор для владельца. Сквозной прогон `NOT RUN`. |
| `i2p_destination_tls` | Контроль unsupported в тесте плана. Этот профиль отсутствует в текущем наборе release authorization и SQL admission. | SAM-адаптер и версионированный демонстрационный путь `NOT IMPLEMENTED`. | Нативная демонстрация расширяемости. Сквозной прогон `NOT RUN`. |

[Профили плана](../../../../../internal/aprime/plan/plan.go#L15) · [Тест профилей плана](../../../../../internal/aprime/plan/plan_test.go#L58) · [Проверка профиля в release authorization](../../../../../internal/aprime/application/releaseauth/service.go#L283) · [Прием SQL](../../../../../sql/operationstore/007_plan_admission.sql) · [Доказательства рабочего direct_mtls](../HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.ru.md)

<a id="где-закреплён-маршрут"></a>

## Где закреплён маршрут

- Release authorization проверяет подпись и сравнивает `transportProfile`, область, principal, `ClientRequestID`, исходную ревизию, дайджест образа и спецификации, cluster identity, пространство имён, Deployment, контейнер и ожидаемый UID. Входное намерение удерживается в аутентифицированном контексте. Сравнение подписанных release claims остаётся отдельной проверкой. [Сверка claims](../../../../../internal/aprime/application/releaseauth/service.go#L244)
- При выпуске dispatch фактическая capability-сессия закреплена за контекстом, политикой, lease/epoch, планом, действием, precondition и capture-пином. В SQL и Go защищённый Create принимает только `direct_mtls`. Сессия включает ID, дайджест, credential дайджест, конечная точка дайджест, leaf SPKI, profile и cluster identity. [SQL Диспетчер](../../../../../sql/operationstore/015_executor_dispatch.sql#L222) · [Session и Transport](../../../../../internal/aprime/application/executor/service.go#L51) · [Проверка контекста PEP](../../../../../internal/aprime/application/executor/service.go#L328)
- `kubesession.Capture` и `kubemutate.Creator` используют точный HTTPS конечная точка с IP и закреплённым сертификатом. `kubemutate` создаёт ограниченный transport без ambient proxy и автоматических переходов. Отдельный `kubeobserve.Reader` выполняет точный свежий HTTPS GET со своими Observe credentials. `securetls` требует TLS 1.3, проверяет CA, имя и leaf SPKI сервера и загружает отдельный клиентский сертификат с ключом. [захват](../../../../../internal/aprime/adapters/kubesession/session.go#L48) · [создавать](../../../../../internal/aprime/adapters/kubemutate/create.go#L144) · [наблюдать](../../../../../internal/aprime/adapters/kubeobserve/reader.go#L41) · [TLS](../../../../../internal/aprime/adapters/securetls/config.go#L78)

<a id="точки-будущего-подключения"></a>

## Точки будущего подключения

Ввод нового маршрута — отдельный вертикальный срез. Использовать определённый потребителем `executor.Transport.Send` для MutateOwned и границу `kubeobserve` для независимого Observe. Провязать реализацию в `bootstrap/executor` для v2/proxy и в `bootstrap/observation` для соответствующего Observe. SOCKS/SAM, DNS-выбор, dial, TLS и чтение настроек остаются в адаптерах и точках сборки. Domain/application получают типизированный профиль и pinned session без сетевого I/O. [Исполнитель v2](../../../../../internal/aprime/bootstrap/executor/v2.go#L47) · [Прокси](../../../../../internal/aprime/bootstrap/executor/proxy.go#L65) · [Наблюдать за составом](../../../../../internal/aprime/bootstrap/observation/run.go#L31) · [Принятые зависимости](../ADR-2026-10-22-PACKAGE-LAYOUT.ru.md)

Для Tor предложенная регистрация связывает точный SOCKS конечная точка с одним FQDN и портом целевого сервиса. Имя передаётся прокси в `CONNECT` как доменное имя, без системного DNS на стороне Lab. TLS проверяет точно это имя, CA и SPKI. MutateOwned и Observe используют разные синтетические клиентские удостоверения. Для I2P предложенная регистрация закрепляет SAM конечная точка, версию STREAM, полные байты собственного Destination, ожидаемое TLS-имя и SPKI. В тесте `STREAM CONNECT` получает зарегистрированный Destination. Имя `.b32.i2p` служит для идентичности, а путь задаёт Destination. [Спецификация Tor SOCKS](https://spec.torproject.org/socks-extensions.html) · [SAM STREAM CONNECT](https://i2p.net/en/docs/api/samv3/#sam-virtual-streams-connect)

Существующие проверки SQL, PEP и captures должны согласованно разрешить только квалифицированную связку `profile + scope + session + target` после принятия контракта. Адаптер вызывает `Claim` один раз, а PEP повторно проверяет полномочия после TLS и перед записью HTTP. Независимый журнал Use и условия закрытия при восстановлении остаются частью решения. Несовпадение маршрута, сессии, срока или цели означает отказ. После возможной отправки сохраняются маркер и неопределённость, сверка идёт через Witness. Redirect, proxy из окружения, повтор и переход на другой профиль запрещены. HTTP 201 является транспортной квитанцией. Исход подтверждается отдельным наблюдением и подписанным envelope по действующему контракту. [Однократное разрешение](../../../../../internal/aprime/application/executor/service.go#L140) · [Аттестация ADR](../ADR-2026-09-29-ATTESTATION-INTEROP.ru.md)

Включение Tor в разрешённые claims само по себе не добавляет маршрут исполнения. Для I2P нужен отдельно согласованный демонстрационный профиль. Для обеих реализаций подписи и правила схем проходят квалификацию в явной версии протокола.

<a id="реализация-транспорта-tor-после-инвентаризации"></a>

## Реализация транспорта Tor после инвентаризации

`kubesession.CaptureTorExit` закрепляет канонический HTTPS origin с точным DNS-именем и числовой адрес SOCKS. Для новой сессии `EndpointDigest` имеет вид `sha256:<hex>` от UTF-8 строки `"aprime/tor-exit-route/v1\n" + origin + "\n" + socksAddress`. CA и сертификат клиента считываются один раз. Имя TLS, SPKI и дайджест клиентского сертификата сверяются с закреплённой сессией.

`kubemutate.NewTorExitTLS` принимает эту сессию и текущую authority для точного Create v2. Адаптер отправляет один SOCKS5 CONNECT с доменным именем и выполняет TLS 1.3 с клиентским сертификатом по тому же потоку. Требуется выделенный SOCKS listener без аутентификации SOCKS. PEP и authority повторно проверяются после TLS перед POST. Результат содержит HTTP-статус и SHA-256 ответа.

<a id="executor-v2-dispatch-proxy-и-sql"></a>

## Executor v2, dispatch-proxy и SQL

Для Tor оба CLI, `aprime-executor-v2` и `aprime-dispatch-proxy`, принимают доверенную конфигурацию `aprime-dispatch-proxy/v3`. В её `Executor.Session` закрепляется `Profile: tor_exit_tls`. Поля `Executor.Kubernetes.Endpoint` и `Executor.Kubernetes.SOCKSAddress` задают HTTPS origin и числовой адрес SOCKS соответственно. Регистрация работы в Dispatch Authority включает полную сессию команды. Перед Create действуют независимые fence, anchor и реестр непрерывности. Самостоятельный `aprime-executor/v2` и proxy v1/v2 допускают только прямой маршрут.

1. Применить [миграцию 032](../../../../../sql/operationstore/032_tor_exit_dispatch.sql) после 031. Для авторизованного intent `tor_exit_tls` координатор вызывает `issue_admitted_session` для работник и передаёт дайджест Tor-маршрута в `config_digest`.
2. Тем же координатором вызвать `pipeline_api.pin_tor_dispatch_session(session_id, credential_digest, route_digest)`. Дайджест удостоверения вычисляется от DER клиентского сертификата. SQL сверяет живую scoped сессию, LOGIN/OID, профиль intent и выданный дайджест маршрута. Точный повтор закрепления допустим.
3. Использовать полученный `Session.EndpointDigest` в поле `spec.target.endpointDigest` подписанной квалификации и в доверенном `ExpectedPlatform.Target.EndpointDigest`. Сохранить привязку к зарегистрированному кластеру и SPKI, точному пространство имён, Deployment, контейнеру, образу и владельцу. При резервировании, записи маркера, consume и проверке после TLS SQL пересобирает ту же команду. Для Tor обязательна замороженная авторизация профиля `aprime/deployment-template-bytes/v2`.

Тесты загрузки обоих CLI выполняются до подключения к БД. Тесты транспорта используют SOCKS и TLS на `net.Pipe` с синтетической PKI. Применение 032 в PostgreSQL и сквозной Tor имеют статус `NOT RUN`.

<a id="observationwitness-для-квалифицированного-pod"></a>

## ObservationWitness для квалифицированного Pod

`aprime-pod-witness` использует тот же квалифицированный HTTPS origin и числовой SOCKS listener, что и Create. В конфигурации `aprime-pod-process/v1` у Witness указать `Kubernetes.Profile = tor_exit_tls`, `Kubernetes.Endpoint`, `Kubernetes.SOCKSAddress` и `Kubernetes.ObserveSession` с полями `ID`, `Digest`, `CredentialDigest`. В `Kubernetes.TLS` указать отдельный клиентский сертификат Observe с только для чтения Kubernetes RBAC и его ключ. Свой LOGIN OperationStore и ключ подписи Witness остаются отдельными. В `Scope.EndpointDigest` и подписанной квалификации закрепляется тот же дайджест маршрута, что и для Create.

1. Применить [миграцию 033](../../../../../sql/operationstore/033_tor_pod_observation.sql) после 032. В рамках того же scope зарегистрировать LOGIN Witness с purpose `observer` в admission и как `witness` с его ключом подписи в `pod_principals`.
2. Координатор выдаёт этому LOGIN отдельную сессию через `issue_admitted_session` для того же intent и revision. В `config_digest` передаётся `sha256:<hex>` от UTF-8 строки `"aprime/tor-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`. `credentialDigest` вычисляется от DER сертификата клиента Observe.
3. После dispatch контроллер вызывает `issue_tor_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`. Сессия должна покрывать окно challenge и обслуживает один раунд. Доверенная конфигурация Witness фиксирует возвращённый `ObserveSession` и сверяет его на каждом шаге. Для нового раунда требуется новая сессия.

Каждый из восьми учтённых GET использует один свежий SOCKS5 CONNECT с доменным именем и TLS 1.3 на том же соединении. Witness проверяет CA, имя и SPKI, сроки сертификатов и окно challenge. Отказ маршрута или чужой TLS приводят к отказу сбора без подписи. Фиксация и подпись outcome повторно строят дайджест маршрута из того же раунда. Формат подписанного Pod challenge остаётся `aprime-pod-observation/v1`.

Офлайн-проверки используют синтетический SOCKS/mTLS на `net.Pipe` и подписанные фикстуры Pod. Применение 033 в PostgreSQL и сквозной прогон через Tor имеют статус `NOT RUN`.

Для доставки отзыва через Tor используйте [закреплённый feed и run-next](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.md#доставка-снимка-доверия-v2-через-tor). Маршрут feed задаётся отдельно от Kubernetes origin. Полный порядок после переустановки описан в [сценарии приёмки Tor](TOR-END-TO-END.ru.md).

<a id="транспорт-i2p_destination_tls"></a>

## Транспорт `i2p_destination_tls`

`i2proute.Capture` закрепляет числовой SAM конечная точка, полный публичный Destination в каноническом I2P Base64 с padding, серверный SPKI, CA и DER клиентского сертификата. Имя TLS вычисляется как lowercase Base32 без padding от SHA-256 бинарного Destination с суффиксом `.b32.i2p`. Логическая HTTPS-цель использует порт 443. Сам порт локального TLS backend задаётся туннелем целевого роутера.

`RouteDigest` вычисляется как `sha256:<hex>` от UTF-8 строки из полей, разделённых LF без завершающего LF:

~~~text
aprime/i2p-destination-route/v1
3.1
<SAM IP:port>
<полный канонический Destination>
<вычисленное TLS-имя>
<sha256:hex серверного SPKI>
~~~

`Route.DialTLSContext` открывает временную STREAM-сессию SAM 3.1. Второе соединение с тем же SAM конечная точка отправляет ровно один `STREAM CONNECT` с закреплённым Destination. После успешного ответа на том же потоке устанавливается TLS 1.3 с проверкой цепочки, имени, времени и SPKI. Закрытие управляющего сокета завершает поток. Невалидные ответы SAM и ошибки TLS приводят к отказу соединения.

Проверки SAM и TLS используют `net.Pipe` и синтетическую PKI. Совместимость с живым `i2pd` имеет статус `NOT RUN`.

<a id="executor-v2-и-dispatch-proxy-для-i2p"></a>

### Executor v2 и dispatch-proxy для I2P

Оба CLI принимают I2P в доверенной конфигурации `aprime-dispatch-proxy/v3` с независимым реестром непрерывности. `Executor.Session.Profile` и подписанный `transportProfile` должны быть `i2p_destination_tls`. `Executor.Kubernetes.Endpoint` имеет вид `https://<вычисленное .b32.i2p-имя>`. `SAMAddress` и `Destination` задают числовой SAM конечная точка и полный публичный Destination.

1. Применить [миграцию 034](../../../../../sql/operationstore/034_i2p_dispatch.sql) после 033. Для intent с шаблоном `aprime/deployment-template-bytes/v2` координатор выдаёт работник-сессию через `issue_admitted_session` с `config_digest`, равным дайджесту маршрута I2P.
2. Тем же координатором вызвать `pipeline_api.pin_i2p_dispatch_session(session_id, credential_digest, route_digest)`. `credential_digest` вычисляется от DER сертификата клиента. Точный повтор допускается, конфликтующий pin приводит к отказу.
3. Использовать `route_digest` в `Session.EndpointDigest` и `spec.target.endpointDigest` подписанной квалификации. Сессия, доверенная конфигурация и квалификация сверяют тот же маршрут и SPKI. Авторизация связывает профиль с точным намерением и шаблоном.

Executor вызывает существующий PEP и проверку текущей политики после TLS перед единственным POST. Общий лимит Executor v2 составляет 30 секунд, включая SAM, TLS и проверки перед записью. Офлайн-стенд с синтетическим SAM подтверждает один Create и отказ до HTTP при смене политики или отказе continuity gate. Применение 034 в PostgreSQL и сквозной прогон — `NOT RUN`.

<a id="независимый-observationwitness-для-i2p"></a>

### Независимый ObservationWitness для I2P

В конфигурации `aprime-pod-process/v1` указать `Kubernetes.Profile = i2p_destination_tls`, `Endpoint`, `SAMAddress`, `Destination` и `ObserveSession`. TLS-настройки содержат отдельный клиентский сертификат Observe с только для чтения RBAC и его ключ. Имя, CA, серверный SPKI и `Scope.EndpointDigest` соответствуют той же квалифицированной цели, что и для Create.

1. Применить [миграцию 035](../../../../../sql/operationstore/035_i2p_pod_observation.sql) после 034. Зарегистрировать LOGIN Witness с purpose `observer` в admission и `witness` с отдельным ключом подписи в `pod_principals`.
2. Для того же intent и revision координатор выдаёт этому LOGIN Observe-сессию. В `config_digest` передаётся `sha256:<hex>` от UTF-8 строки `"aprime/i2p-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`. Дайджест удостоверения вычисляется от DER сертификата Observe.
3. После dispatch контроллер вызывает `issue_i2p_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`. Время жизни Observe-сессии покрывает окно challenge. Сессия закрепляется за одним раундом. Возвращённый `ObserveSession` фиксируется в доверенной конфигурации Witness.

Witness сверяет pin при claim, после каждого списания контакта и перед отправкой подписи. Каждый из восьми GET выполняется в свежем SAM/TLS-потоке в пределах challenge. Сертификат клиента и проверенная цепочка сервера проверяются по часам primary. Подмена маршрута или сессии прерывает сбор. Существующий подписанный `aprime-pod-observation/v1` закрепляет маршрут и точную цель. Применение 035 в PostgreSQL и сквозной прогон через живой `i2pd` имеют статус `NOT RUN`.

<a id="выпуск-и-независимая-проверка-v2-outcome-для-i2p"></a>

### Выпуск и независимая проверка v2 outcome для I2P

При выпуске v2 retained request и terminal context фиксируют `i2p_destination_tls`. Чтение доказательства для freeze и signing использует закреплённый дайджест маршрута из 033/035. Этот дайджест связывает `target.endpointDigest` с подписанными Witness и qualification, а также с областью действия outcome authority. Подписант сверяет доказательства под блокировками и подписывает DSSE PAE замороженных байтов.

`aprime-pod-outcome-verify` использует независимо сохранённые request, точную область цели и публичные корни для outcome, Witness и qualification. Проверка сверяет профиль в обоих контекстах, подписанный маршрут и SPKI. Офлайн-тест передаёт CLI точный envelope, выпущенный с синтетическим подписантом P-256. Подмена профиля, маршрута или подписанного доказательства Witness приводит к отказу. Офлайн-приёмка подтверждает доверие на момент заданных снимков. Сквозной прогон с PostgreSQL, KMS и живым `i2pd` имеет статус `NOT RUN`.

Для доставки отзыва в независимый consumer настройте [публикацию, relay и run-next через SAM/TLS](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.md#доставка-снимка-доверия-v2-через-i2p). Маршрут feed закрепляется отдельно от маршрута Kubernetes.

[Исходный документ](../../../../../handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.md)
