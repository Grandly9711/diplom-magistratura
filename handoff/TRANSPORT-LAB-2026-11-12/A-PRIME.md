# Транспорт A′ на проверенной ревизии

Инвентаризация выполнена по Git `def539d0e35ec9b869e93cf4eb949cab514df071`.
Локальная работа и материалы переноса учитываются по отдельной
инструкции. Сетевые проверки этого этапа имеют статус `NOT RUN`.

| Профиль | Планирование и проверка claims | Фактическая отправка и чтение | Статус стенда |
| --- | --- | --- | --- |
| `direct_mtls` | Допустимый профиль плана, SQL admission и release authorization. | Рабочий защищённый Create через proxy v3 и отдельный Observe. Предыдущая приёмка прошла в другом Docker-контуре. | Базовый контроль. Новый прогон `NOT RUN`. |
| `tor_exit_tls` | Распознаётся в плане, SQL admission и release authorization. | SOCKS-адаптер и защищённый срез Executor/Observe `NOT IMPLEMENTED`. | Выбран для проекта. Сквозной прогон `NOT RUN`. |
| `tor_onion_mtls` | Распознаётся в плане, SQL admission и release authorization. | Onion-адаптер и защищённый срез Executor/Observe `NOT IMPLEMENTED`. | Резервный выбор для владельца. Сквозной прогон `NOT RUN`. |
| `i2p_destination_tls` | Контроль unsupported в тесте плана. Этот профиль отсутствует в текущем наборе release authorization и SQL admission. | SAM-адаптер и версионированный демонстрационный путь `NOT IMPLEMENTED`. | Нативная демонстрация расширяемости. Сквозной прогон `NOT RUN`. |

[Профили плана](../../internal/aprime/plan/plan.go#L15) ·
[Отрицательный тест I2P](../../internal/aprime/plan/plan_test.go#L108) ·
[Проверка профиля в release authorization](../../internal/aprime/application/releaseauth/service.go#L283) ·
[SQL admission](../../sql/operationstore/007_plan_admission.sql) ·
[Доказательства рабочего direct_mtls](../HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md)

## Где закреплён маршрут

- Release authorization проверяет подпись и сравнивает
  `transportProfile`, область, principal, `ClientRequestID`, исходную
  ревизию, digest образа и спецификации, cluster identity, namespace,
  Deployment, контейнер и ожидаемый UID. Входное намерение удерживается
  в аутентифицированном контексте. Сравнение подписанных release claims
  остаётся отдельной проверкой. [Сверка claims](../../internal/aprime/application/releaseauth/service.go#L244)
- При выпуске dispatch фактическая capability-сессия закреплена за
  контекстом, политикой, lease/epoch, планом, действием, precondition
  и capture-пином. В SQL и Go защищённый Create принимает только
  `direct_mtls`. Сессия включает ID, digest, credential digest,
  endpoint digest, leaf SPKI, profile и cluster identity.
  [SQL dispatch](../../sql/operationstore/015_executor_dispatch.sql#L222) ·
  [Session и Transport](../../internal/aprime/application/executor/service.go#L51) ·
  [Проверка контекста PEP](../../internal/aprime/application/executor/service.go#L328)
- `kubesession.Capture` и `kubemutate.Creator` используют точный HTTPS
  endpoint с IP и закреплённым сертификатом. `kubemutate` создаёт
  ограниченный transport без ambient proxy и автоматических переходов.
  Отдельный `kubeobserve.Reader` выполняет точный свежий HTTPS GET со
  своими Observe credentials. `securetls` требует TLS 1.3,
  проверяет CA, имя и leaf SPKI сервера и загружает отдельный
  клиентский сертификат с ключом.
  [Capture](../../internal/aprime/adapters/kubesession/session.go#L48) ·
  [Create](../../internal/aprime/adapters/kubemutate/create.go#L144) ·
  [Observe](../../internal/aprime/adapters/kubeobserve/reader.go#L41) ·
  [TLS](../../internal/aprime/adapters/securetls/config.go#L78)

## Точки будущего подключения

Ввод нового маршрута — отдельный вертикальный срез. Использовать
consumer-owned `executor.Transport.Send` для MutateOwned и границу
`kubeobserve` для независимого Observe. Провязать реализацию в
`bootstrap/executor` для v2/proxy и в `bootstrap/observation` для
соответствующего Observe. SOCKS/SAM, DNS-выбор, dial, TLS и чтение
настроек остаются в адаптерах и точках сборки. Domain/application
получают типизированный профиль и pinned session без сетевого I/O.
[Executor v2](../../internal/aprime/bootstrap/executor/v2.go#L47) ·
[Proxy](../../internal/aprime/bootstrap/executor/proxy.go#L65) ·
[Observe composition](../../internal/aprime/bootstrap/observation/run.go#L31) ·
[Принятые зависимости](../ADR-2026-10-22-PACKAGE-LAYOUT.md)

Для Tor предложенная регистрация связывает точный SOCKS endpoint
с одним FQDN и портом целевого сервиса. Имя передаётся прокси в
`CONNECT` как доменное имя, без системного DNS на стороне Lab. TLS
проверяет точно это имя, CA и SPKI. MutateOwned и Observe используют
разные синтетические клиентские удостоверения. Для I2P предложенная
регистрация закрепляет SAM endpoint, версию STREAM, полные байты
собственного Destination, ожидаемое TLS-имя и SPKI. В тесте
`STREAM CONNECT` получает зарегистрированный Destination. Имя
`.b32.i2p` служит для идентичности, а путь задаёт Destination.
[Спецификация Tor SOCKS](https://spec.torproject.org/socks-extensions.html) ·
[SAM STREAM CONNECT](https://i2p.net/en/docs/api/samv3/#sam-virtual-streams-connect)

Существующие проверки SQL, PEP и captures должны согласованно
разрешить только квалифицированную связку `profile + scope + session +
target` после принятия контракта. Адаптер вызывает `Claim` один раз,
а PEP повторно проверяет полномочия после TLS и перед записью HTTP.
Независимый журнал Use и условия закрытия при восстановлении остаются
частью решения. Несовпадение маршрута, сессии, срока или цели означает
отказ. После возможной отправки сохраняются маркер и неопределённость,
сверка идёт через Witness. Redirect, proxy из окружения, повтор и
переход на другой профиль запрещены. HTTP 201 является транспортной
квитанцией. Исход подтверждается отдельным наблюдением и подписанным
envelope по действующему контракту.
[Однократное разрешение](../../internal/aprime/application/executor/service.go#L140) ·
[Attestation ADR](../ADR-2026-09-29-ATTESTATION-INTEROP.md)

Включение Tor в разрешённые claims само по себе не добавляет маршрут
исполнения. Для I2P нужен отдельно согласованный демонстрационный
профиль. Для обеих реализаций подписи и правила схем проходят
квалификацию в явной версии протокола.

## Реализация транспорта Tor после инвентаризации

`kubesession.CaptureTorExit` закрепляет канонический HTTPS origin
с точным DNS-именем и числовой адрес SOCKS. Для новой сессии
`EndpointDigest` имеет вид `sha256:<hex>` от UTF-8 строки
`"aprime/tor-exit-route/v1\n" + origin + "\n" + socksAddress`.
CA и сертификат клиента считываются один раз. Имя TLS, SPKI и
дайджест клиентского сертификата сверяются с закреплённой сессией.

`kubemutate.NewTorExitTLS` принимает эту сессию и текущую authority
для точного Create v2. Адаптер отправляет один SOCKS5 CONNECT с
доменным именем и выполняет TLS 1.3 с клиентским сертификатом по
тому же потоку. Требуется выделенный SOCKS listener без
аутентификации SOCKS. PEP и authority повторно проверяются после
TLS перед POST. Результат содержит HTTP-статус и SHA-256 ответа.

`executor.NewTorExitTLS` требует внешний recovery gate и явное
совпадение профиля команды и сессии. Рабочие CLI и SQL dispatch
по-прежнему выбирают `direct_mtls`. Сквозной Tor и отдельный Observe
в стенде имеют статус `NOT RUN`. Тесты нового адаптера используют
SOCKS и TLS на `net.Pipe` с синтетической PKI.
