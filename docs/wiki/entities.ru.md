# NeGNU SHUE — справочник сущностей

<details>
<summary>На других языках</summary>

**Русский** · [English](entities.en.md) · [简体中文](entities.zh-CN.md)

</details>

[Обзор](../../README.md) · **Сущности** · [Диаграммы и алгоритмы](workflows.ru.md) · [Справочник модулей](modules.ru.md) · [Криптография и допуск образов](cryptography.ru.md)

Названия в моноширинном шрифте можно искать в JSON или в исходниках Go. Ссылка с именем типа ведёт к его объявлению, а ссылка на метод — к месту, где принимается решение. Примеры ниже описывают один разрешённый выпуск контейнера. [Связи объектов в UML](workflows.ru.md#objects)

**Содержание**

- [Как сопоставить идентификаторы](#identifiers)
- [Цель изменения — TargetSpec](#target)
- [Намерение выпуска и его происхождение](#intent)
- [Операция, план и эффект](#plan)
- [Попытка, допуск Guard и отправка](#attempt)
- [Квалификация платформы и полномочия](#qualification)
- [Задание свидетеля и подписанное наблюдение](#witness)
- [Выбранное свидетельство и финальная запись](#selection)
- [Зафиксированные байты, DSSE и квитанция подписи](#envelope)
- [Кто выбирает обязательный алгоритм](#signature-policy)
- [Ожидания читателя и смысл результата](#verdict)
- [OperationStore, транзакция и квитанция](#storage)
- [Состояние ключей, контрольная точка и внешний минимум](#checkpoint)
- [Публикация, задание доставки и право на отчёт](#queue)
- [Конфигурация получателя и маршрут](#feed)
- [Публикация статуса и жизненный цикл Retain](#gitops)
- [Запись журнала и терминальный просмотрщик](#viewer)

<a id="identifiers"></a>

## Как сопоставить идентификаторы

| Поле | На какой вопрос отвечает | Где его сверяют |
|---|---|---|
| `ClientRequestID` / `OperationID` | Какой запрос приняла CI / какая логическая работа из него следует? | [releaseadmission.Context](../../internal/aprime/application/releaseadmission/service.go#L78) · [effect.Identity](../../internal/aprime/effect/aggregate.go#L15) |
| `EffectID` / `AttemptID` | Какое действие требуется / какую попытку выполнения исследуем? | [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [effect.AttemptSnapshot](../../internal/aprime/effect/aggregate.go#L99) |
| UID / `generation` / `resourceVersion` | Тот ли это экземпляр CR / та ли версия его желаемого состояния / актуально ли прочитанное для следующей записи? | [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) |
| `DeploymentUID`, `ReplicaSetUID`, `PodUID`, `ImageID` | Какую цепочку объектов и какой образ среды исполнения увидели? | [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podoutcomeverify.Result](../../internal/aprime/application/podoutcomeverify/types.go#L118) |
| `SnapshotID` / `Revision` / `Sequence` | Какой поток ключевого состояния / какая публикация этого потока / как далеко продвинулся локальный получатель? | [outcomecurrent.DeliveryPin](../../internal/aprime/application/outcomecurrent/delivery.go#L12) · [outcomecurrent.Floor](../../internal/aprime/application/outcomecurrent/types.go#L47) |

<a id="target"></a>

## Цель изменения — TargetSpec

Инициатор задаёт идентичность кластера, пространство имён, версию API, вид, имя ресурса и имя контейнера. Например, `release` в двух пространствах имён означает две цели. Конструктор проверяет форму поддерживаемой цели Deployment, после чего план сохраняет значение целиком. Физическую идентичность API и удостоверения подключения подтверждают отдельно при регистрации платформы. [Поля цели](../../internal/aprime/target/spec.go) · [target.New](../../internal/aprime/target/spec.go#L43) · [platformqualification.Target](../../internal/aprime/application/platformqualification/service.go#L59)

<a id="intent"></a>

## Намерение выпуска и его происхождение

Выпуск начинается с независимо сохранённых ожиданий CI и подписанного документа о разрешении выпуска. Контекст приёмки связывает намерение с целью и точными данными запроса. Проверяющий сопоставляет материал с доверенным издателем, сроком и ожиданиями. Приёмка использует уже сохранённый документ. Квитанция появляется после подтверждённой транзакции. Подпись запроса сама по себе ещё не сообщает, запущен ли образ. [releaseadmission.Context](../../internal/aprime/application/releaseadmission/service.go#L78) · [releaseauth.Service.Verify](../../internal/aprime/application/releaseauth/service.go#L193) · [Service.AdmitWorkload](../../internal/aprime/application/releaseadmission/service.go#L185)

Если источником служит пользовательский ресурс Kubernetes (`SecureWorkload`), `WorkloadOrigin` сохраняет его UID, поколение, ID запроса и хеш спецификации. Это позволяет сопоставить повторное чтение с исходной приёмкой. При пересоздании одноимённого CR его новый UID требует собственной привязки. [Миграция приёмки](../../sql/operationstore/036_secureworkload_intake.sql) · [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121)

<a id="plan"></a>

## Операция, план и эффект

**Операция** объединяет логическую работу принятого запроса. **План** фиксирует способ изменения, точную цель, ссылки на исходные данные и предусловие. Для создания требуется наблюдение отсутствия цели. Для модели обновления нужны согласованные UID, владелец и версия прочитанного объекта вместе с действующей привязкой. Возможность построить план обновления описывает модель. Проверенные пути исполнения следует смотреть для конкретного профиля. [plan.Metadata](../../internal/aprime/plan/plan.go#L42) · [plan.NewCreate](../../internal/aprime/plan/plan.go#L162) · [plan.NewUpdate](../../internal/aprime/plan/plan.go#L182) · [Стенд Executor v2](../../conformance/executorv2kind)

**Эффект** — действие, вокруг которого группируется история попыток. Его идентичность связывает операцию, эффект и неизменяемый план. Начало попытки и принятие события возвращают новую версию агрегата. Первая попытка, следующая допустимая попытка и повтор одной команды различимы по идентичности и истории. Доменная модель не выполняет сетевую запись. [effect.Identity](../../internal/aprime/effect/aggregate.go#L15) · [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [Effect.BeginAttempt](../../internal/aprime/effect/aggregate.go#L173)

<a id="attempt"></a>

## Попытка, допуск Guard и отправка

`AttemptSnapshot` — снимок одной пронумерованной попытки. Состояние отвечает на вопрос «что уже разрешено заключить об исходе». До отправки Guard сопоставляет попытку, наблюдение и решение. Исполнитель сверяет текущие разрешения с точной командой и фиксирует возможность отправки до обращения к API. Долговечный маркер позволяет восстановить границу, за которой нужна сверка. Ответ сервера переводит работу к проверке. [effect.AttemptSnapshot](../../internal/aprime/effect/aggregate.go#L99) · [releaseadmission.GuardRequest](../../internal/aprime/application/releaseadmission/service.go#L92) · [executor.Service.Execute](../../internal/aprime/application/executor/service.go#L283) · [executor.AuthorizedCommand.Claim](../../internal/aprime/application/executor/service.go#L160)

`indeterminate` сохраняет неопределённость. `reconciled_absent` фиксирует отсутствие объекта на момент наблюдения. `failed_no_effect` требует доказанного отсутствия эффекта в истории этой попытки. Эти результаты дают разные основания для решения о дальнейшей работе. [Диаграмма всех переходов](workflows.ru.md#states) · [uncertainty.Service.Record](../../internal/aprime/application/uncertainty/service.go#L93) · [attempt.Transition](../../internal/aprime/attempt/state.go#L106)

<a id="qualification"></a>

## Квалификация платформы и полномочия

Квалификация — подписанное утверждение о физической платформе и условиях опыта. Оно включает идентичность API и ключ сервера, UID пространства имён и ServiceAccount, целевой контейнер и образ. Независимо заданные идентификатор, ревизия и хеш привязывают проверку к конкретному документу. Изменение ключа, окружения или срока требует новой успешной проверки. Данные о состоянии живого Pod поступают от свидетеля. [platformqualification.Target](../../internal/aprime/application/platformqualification/service.go#L59) · [platformqualification.Service.Verify](../../internal/aprime/application/platformqualification/service.go#L226) · [Проверки квалификации](../../conformance/platformqualification)

<a id="witness"></a>

## Задание свидетеля и подписанное наблюдение

`Challenge` связывает запрос с конкретной работой и сроком. Свидетель с доступом на чтение получает ответы о Deployment, ReplicaSet и Pod. В `Bundle` остаются исходные ответы. Подписываемое сообщение также связывает задание, действующую версию политики и квалификацию платформы. Получатель сохраняет исходные байты и время их приёма. [podobservation.Challenge](../../internal/aprime/application/podobservation/service.go#L71) · [podobservation.Bundle](../../internal/aprime/application/podobservation/service.go#L104) · [podobservation.Service.Collect](../../internal/aprime/application/podobservation/service.go#L270)

При оценке вновь проверяют подпись и извлекают защищённые поля. Сопоставляют связи владельцев ресурсов, UID, состояние контейнера и `ImageID` с ожидаемым образом. В результате видно, какие объекты наблюдались. Утверждение, что именно данный запрос их создал, потребовало бы самостоятельного доказательства. [podobservation.Service.Assess](../../internal/aprime/application/podobservation/service.go#L370) · [Проверка проекции Pod](../../internal/aprime/adapters/observationprojection/pod.go) · [podoutcomeverify.WitnessProof](../../internal/aprime/application/podoutcomeverify/types.go#L35)

<a id="selection"></a>

## Выбранное свидетельство и финальная запись

`Binding` хранит ID выбора и попытки, хеши подписанных байтов, физические UID, квалификацию и срок. Выбор позволяет позднее назвать точное свидетельство. `Completion` связывает его с финальной записью операции и попытки, идентификатором и хешем плана и контекстом CI. Финализатор результата повторно оценивает данные под блокировками и проверяет ожидаемые версии. Если транзакция не подтверждена, вызывающий читает сохранённый результат по стабильному ID. [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podselection.Service.Record](../../internal/aprime/application/podselection/service.go#L151) · [podfinalization.Completion](../../internal/aprime/application/podfinalization/service.go#L71) · [podfinalization.Service.Finalize](../../internal/aprime/application/podfinalization/service.go#L126)

<a id="envelope"></a>

## Зафиксированные байты, DSSE и квитанция подписи

После финализации составляется утверждение in-toto о результате. `Freeze` закрепляет его точные байты для попытки. Сервис подписи использует зафиксированное содержимое, учитывает обращения к KMS и проверяет полученную подпись. DSSE хранит тип содержимого, сами байты в кодировке Base64 и подпись. Читатель выбирает доверенные ключи из собственной регистрации. Хеш помогает идентифицировать байты, а подлинность устанавливает проверка подписи. [podoutcome.Service.Freeze](../../internal/aprime/application/podoutcome/service.go#L158) · [outcomefreeze.FrozenPayload](../../internal/aprime/application/outcomefreeze/service.go#L63) · [outcomesign.PodService.Sign](../../internal/aprime/application/outcomesign/pod.go#L73) · [Адаптер KMS](../../internal/aprime/adapters/outcomekms/openbao.go)

Квитанция подписания связывает выданный результат с попыткой и зафиксированными байтами. Издатель дополнительно сопоставляет её с независимо прочитанной записью принятой операции и с целевым CR. Квитанция другой попытки меняет эту связь и должна быть отвергнута. [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [Регистрация публикации](../../conformance/podoutcomeverify/README.md)

<a id="signature-policy"></a>

## Кто выбирает обязательный алгоритм

Оператор задаёт профиль до чтения отчёта. Классический режим использует ключ P‑256 из документа полномочий. В строгом режиме добавляется независимый корень ML‑DSA‑44 и подписанное им делегирование. В обоих режимах подписи охватывают точные байты одного Statement. Внешние конверты имеют разные digest. [Enrollment](../../internal/aprime/adapters/outcomehybrid/verify.go#L36) · [DelegationInput](../../internal/aprime/adapters/outcomehybrid/verify.go#L64) · [Криптография и допуск образов](cryptography.ru.md#signature)

<a id="verdict"></a>

## Ожидания читателя и смысл результата

`Expected` поставляет доверенная сторона до открытия кандидата. В нём закреплены финализация, план, версии, контекст и ожидаемые данные Pod. Исторический проверяющий проверяет внешнюю подпись, исходное свидетельство и квалификацию на явно заданный `AsOf`. `EvidenceReceivedAt` относится к регистрации наблюдения, `ValidUntil` ограничивает временной вывод. `CISuccess` описывает выполнение условий данного запроса. `CurrentTrust` в историческом режиме остаётся `false`. [podoutcome.Expected](../../internal/aprime/application/podoutcome/service.go#L46) · [podoutcomeverify.Service.Verify](../../internal/aprime/application/podoutcomeverify/service.go#L76) · [podoutcomeverify.Result](../../internal/aprime/application/podoutcomeverify/types.go#L118)

<a id="storage"></a>

## OperationStore, транзакция и квитанция

OperationStore — журнал работы на стороне исполнителя. В нём связаны приёмка, план, версии попыток, выбор свидетельства и подписанные байты. Прикладной код получает интерфейс с правами для конкретной роли. Транзакция сравнивает ожидаемые версии под блокировкой и фиксирует связанные изменения вместе. Квитанция называет подтверждённую запись. Если ответ на commit потерян, состояние устанавливают чтением по стабильному идентификатору. Для самостоятельной проверки получателю нужны исходные подписанные байты. [Миграции и инварианты](../../sql/operationstore/README.md) · [Принятая попытка](../../sql/operationstore/037_secureworkload_attempt.sql) · [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46)

Состояние разрешений отправки, контрольная отметка журнала отправок и регистрация экземпляра этой службы в профилях восстановления находятся в отдельных хранилищах. Так можно сверить восстановленную копию с сохранённой независимо отметкой. У получателя своя контрольная точка состояния ключей. Эти записи отвечают на разные вопросы — «можно ли отправить команду» и «какое состояние ключей уже принял читатель». [Допуск к отправке](../../sql/dispatchgate/README.md) · [Журнал разрешений](../../sql/dispatchfence/README.md) · [Отметка журнала](../../sql/dispatchanchor/README.md) · [Регистрация экземпляра](../../sql/dispatchcontinuity/README.md) · [Контрольная точка потребителя](#checkpoint)

<a id="checkpoint"></a>

## Состояние ключей, контрольная точка и внешний минимум

Потоки полномочий подписанта результата и свидетеля раздельны. `Head` контрольной точки хранит оба подписанных состояния и последовательность, `Floor` связывает номер с хешем и регистрацией получателя в другом контуре восстановления. Ещё один объект, `podobservation.Head`, указывает активную политику исполнителя. Текущий проверяющий повторно сверяет эту политику, время и зафиксированные состояния вокруг записи контрольной точки. [outcomecurrent.Head](../../internal/aprime/application/outcomecurrent/types.go#L30) · [outcomecurrent.Floor](../../internal/aprime/application/outcomecurrent/types.go#L47) · [outcomecurrent.PodService.Verify](../../internal/aprime/application/outcomecurrent/pod.go#L107) · [Активная политика](../../internal/aprime/application/podobservation/service.go)

При восстановлении более старого локального файла независимый минимум обнаруживает отставание или другой хеш на том же номере. Восстановление сверяет подписанное состояние перед записью подтверждённой копии. Совместный откат обеих независимых копий лежит за пределами этой проверки. [outcomecurrent.PodService.Adopt](../../internal/aprime/application/outcomecurrent/pod.go#L79) · [checkpointfence.Store.Update](../../internal/aprime/application/checkpointfence/fence.go#L86) · [checkpointfence.Store.Recover](../../internal/aprime/application/checkpointfence/fence.go#L127) · [Опыт с отзывом](../trust-revocation.md)

<a id="queue"></a>

## Публикация, задание доставки и право на отчёт

`DeliveryPin` задаёт назначение, поток, ревизию, эпоху, хеш и интервал конкретного подписанного запрета. Relay переносит эти метаданные в очередь независимо зарегистрированного потребителя. `Scope` задаёт экземпляр службы, контрольную точку, регистрацию и поток. Эти поля отличают одинаковый номер ревизии в двух очередях. [truststatepublish.Event](../../internal/aprime/application/truststatepublish/event.go#L10) · [outcomecurrent.DeliveryPin](../../internal/aprime/application/outcomecurrent/delivery.go#L12) · [deliverydispatch.Relay](../../internal/aprime/application/deliverydispatch/relay.go#L46) · [deliveryjob.Scope](../../internal/aprime/application/deliveryjob/service.go#L25)

`Status` показывает `queued`, `claimed`, `completed` или иное состояние обработки. После выбора живого задания `Claim` выдаёт работнику закрытый токен для отчёта. Завершение требует квитанции о продвижении именно этого получателя. Запись `attention_required` оставляет оператору проверяемую историю. О завершении судят по состоянию очереди и квитанции, а о текущем доверии — по отдельной проверке результата. [deliveryjob.Status](../../internal/aprime/application/deliveryjob/service.go#L49) · [deliveryjob.Claim](../../internal/aprime/application/deliveryjob/service.go#L87) · [deliveryjob.RunNext](../../internal/aprime/application/deliveryjob/next.go#L22) · [Алгоритм доставки](workflows.ru.md#delivery)

<a id="feed"></a>

## Конфигурация получателя и маршрут

Конфигурация выбирает один HTTPS-источник и один способ доступа — прямой mTLS, Tor через SOCKS или I2P через SAM. В Tor-профиле хеш маршрута связывает HTTPS endpoint и числовой адрес прокси, `CADigest` фиксирует файл CA, `CredentialDigest` — DER листового сертификата самого читателя. Закреплённый ключ сервера проверяют при TLS. Пустой SOCKS-адрес останавливает загрузку маршрута до взятия задания. Время действия локального удостоверения читателя проверяется при создании клиента и перед подключением. [PodFeedConfig.Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44) · [PodFeedConfig.Open](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L68) · [TorFeedConfig.open](../../internal/aprime/bootstrap/truststatedelivery/tor.go#L34) · [truststatehttp.NewTorExitClient](../../internal/aprime/adapters/truststatehttp/client.go#L78)

<a id="gitops"></a>

## Публикация статуса и жизненный цикл Retain

`PublicationTarget` задаёт кластер, имя, UID и поколение CR для публикации. Издатель связывает отдельно полученные сведения об операции и попытке с квитанцией подписания, повторяет историческую проверку и формирует запись в `status`. Argo CD читает эту проекцию. Время оценки относится к конкретному подписанному результату. [podoutcomeverify.PublicationTarget](../../internal/aprime/application/podoutcomeverify/publication.go#L19) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [secureworkload.PublishOnce](../../internal/aprime/adapters/secureworkload/publish.go#L36) · [Правила здоровья Argo CD](../../k8s/argocd/secureworkload-health.lua)

`Registration` связывает принятый UID с планом, БД и группой API. `Observation` описывает свежее чтение CR, включая версию, признак удаления и наличие своего финализатора. `Decision` возвращается из БД после фиксации решения. Для изменения записи в метаданных контроллер предъявляет UID и `resourceVersion` и сохраняет чужие финализаторы. Отдельная квитанция привязывает первое закрытие к плану и операции. Доступность приложения измеряют своим запросом к нему. [workloadretain.Registration](../../internal/aprime/application/workloadretain/retain.go#L18) · [workloadretain.Observation](../../internal/aprime/application/workloadretain/retain.go#L55) · [workloadretain.Decision](../../internal/aprime/application/workloadretain/retain.go#L72) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) · [Схема 039](../../sql/operationstore/039_secureworkload_finalizer.sql)

<a id="viewer"></a>

## Запись журнала и терминальный просмотрщик

Просмотрщик преобразует строки JSON или JSONL в `Record` для экрана или текстового вывода. Откройте один и тот же сохранённый журнал в обоих режимах, чтобы сопоставить участника, событие и счётчик. Решение о подписи, текущем доверии или закрытии плана остаётся у компонента, выдавшего первичный отчёт. Для CI сохраняйте код завершения проверяющего. [Record](../../aprime-tui-cicada/aprime_tui.py#L59) · [main](../../aprime-tui-cicada/aprime_tui.py#L953) · [Пример входного журнала](../../aprime-tui-cicada/transport.jsonl)
