# Dispatch gate: граница authoritative store и отрицательные проверки

Дата: 15.10.2026. Автор и владелец среза: Codex. База `94e1238`.
Редакция 2 — ответ на DGR-01…04 из
[ревью Claude](REVIEW-claude-dispatch-gate-store-boundary-2026-10-15.md).
Редакция 3 — DGR-05 из [перепроверки Claude](RECHECK-claude-dispatch-gate-store-boundary-2026-10-15.md):
отказ непотреблённого marker после вытеснения claim, DG-28; ссылки на отдельный
срез типов/портов и reference model. Изменения ред. 3 ещё не рассмотрены независимо.
Редакция 4 — ответ на GR-01/02 из
[ревью модели Claude](REVIEW-claude-dispatch-gate-model-2026-10-15.md):
отказ marker без caller CAS общего ledger и проверка истории Changing при abort.
Ред. 3 рассмотрена без блокирующих замечаний; исправления ред. 4 ждут перепроверки.
Редакция 5 — 16.10.2026, принятые владельцем К22/К23 контракта 5.12:
roster/incarnation bindings, смена roster против consume (DG-29/RG-T13),
incident и объявленное новое поколение (DG-30/RG-T14). Ред. 4 и Go/TLA+
независимо перепроверены Claude; новое расширение ждёт отдельного review.
Редакция 6 — 16.10.2026, К24 контракта 5.13: отдельная suspend-only роль,
типизированное observation, запрет stale gate CAS, DG-31. SQL-часть К22/К23
независимо принята Claude (`0e9b83d`); К24 ждёт отдельного review.
**TARGET / спецификация для повторного независимого ревью перед реализацией.**
Приняты [ADR gate](ADR-2026-10-15-ADMISSION-CHANGE-GATE.md) и К20
[контракта ред. 5.9](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md).
Часть операций теперь объявлена как [Go-порты](../internal/aprime/application/gate_ports.go)
и проверяется [reference model](../conformance/dispatchgate/README.md).
Это не runtime adapter или принятая миграция PostgreSQL.

Это следующий документальный срез после
[ревью Claude](REVIEW-claude-adr-admission-change-gate-2026-10-15.md).
Он уточняет store-границу принятого
[протокола ред. 5](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md),
не заменяет AR-01…10 и не принимает фактическое основание непрерывности.
**Полная приёмка DG-01…31, AC-01…15, CT-01…07 и B3-01…14 — NOT RUN; B3 выключен.**
Частичное модельное покрытие учитывается [отдельно](HANDOFF-codex-dispatch-gate-model-2026-10-15.md).

## 1. Где заканчивается существующий код

В [application/ports.go](../internal/aprime/application/ports.go)
`AttemptStore.CommitAttempt` создаёт ровно один `Proposed`. В нём нет
Guard, reservation, marker, hold release или внешнего I/O. Его договор
не расширяется скрытым изменением смысла метода.

В [Effect](../internal/aprime/effect/aggregate.go) уже есть локальная
трансформация `DispatchCommitted`, сохраняющая `may_have_been_sent`.
Она проверяет структуру и FSM, но не аутентифицирует worker, не читает
gate и не выполняет SQL. Вызов `Effect.Advance` не даёт права отправки.

Нужны отдельные driven ports для dispatch и управления gate. До их
реализации здесь нет нового пути выполнения защищённой мутации. Приёмка
модели, реального PostgreSQL, PEP и Kubernetes учитывается раздельно.

## 2. Ключ барьера и полнота области

Единственный авторитетный gate для процедуры адресуется парой
`(externally pinned StoreIdentity, PhysicalClusterID)`.
`StoreIdentity` означает полную существующую тройку UUID/schema/canonicalization,
а не только UUID. `PhysicalClusterID` — устойчивый ключ **физического кластера**
из удостоверенной платформой регистрации. Это не hash endpoint+CA/SPKI,
не kubeconfig context, не произвольная строка caller и не самоудостоверенный
UID, прочитанный с неизвестного API endpoint.

Регистрация связывает PhysicalClusterID с полным удостоверенным roster
допустимых endpoints/backends/routes, их TLS identity и версией roster по AR-06.
Два адреса одного кластера разрешаются в один PhysicalClusterID и один gate;
один URL не может создать второй gate. Endpoint вне roster или неоднозначная
привязка дают отказ. Изменение roster требует принятой проверки профиля;
старый route binding нельзя молча перенести на новый endpoint/кластер.

Контракт 5.10–5.12 закрепляет эту физическую identity, а RG-02 задаёт
неизменяемую каноническую строку. Она разрешается через удостоверенную
регистрацию в PhysicalClusterID и проверяется вместе с exact route/TLS binding;
сама строка caller не создаёт регистрацию или gate.

Gate является общим родителем всех ControlDomain/Placement/Coordination
этого кластера. Это cluster-scoped запись в общем authoritative store,
не singleton для разных кластеров и не перечень независимых флагов worker.
Пауза не сужается до namespace, selector или текущего списка активных hold.

Первичное подключение кластера создаёт закрытое состояние. Его первое
открытие требует отдельного bootstrap/readiness договора; отсутствие старых
marker само по себе не открывает gate. Этот срез проектирует смену уже
квалифицированного P0, а не обходит квалификацию первым `INSERT Open`.

Каждая marker-транзакция и каждый B3 release обязаны заблокировать этот
общий родитель, даже если их Placement создан после начала процедуры.
Регистрация, активация и иные membership change ControlDomain/Placement/
Coordination также берут этот lock и изменяют `scope_set_version` атомарно.
Обход существующих Placement с установкой локальных `closed` недостаточен:
между чтением списка и его концом может зарегистрироваться новая область.

Для первого профиля все A′ writers кластера должны пользоваться этим общим
порядком. Несколько независимых store для того же кластера без общего
барьера, обходной legacy writer, неучтённый route или скрытый transport retry
делают полноту неподтверждённой. Процедура в такой конфигурации не разрешена;
данный срез не создаёт межбазовый distributed barrier.

Связь области с родительским кластером неизменяема для сохранённой истории.
Нельзя перенести Placement/marker в другой gate обновлением foreign key.
Новая привязка требует собственной идентичности и проверок; старые markers
остаются в исходной области. Удаление текущей Operation не удаляет их.

## 3. Разные версии и записи

Это логические записи для проектирования схемы, не DDL.

| Запись/поле | Назначение, источник и отказ |
|---|---|
| `ClusterGate` | Создаётся только процедурой подключения проверенного кластера, первоначально закрытым. Runtime не создаёт его при чтении/marker. Отсутствие, неподдерживаемый формат или несовпавший store дают отказ. |
| `gate_version` | Монотонный CAS каждого изменения стадии gate, включая закрытие, incident и возобновление. Не равен claim epoch и не вычисляется из digest admission. Удаление/повторное создание не может сбросить поколение. |
| `admission_epoch` | Идентифицирует принятый жизненный цикл эффективного профиля. Новый Open получает новый epoch даже при возврате к прежнему содержимому. Совпадение inventory не возвращает прежнее разрешение. |
| `change_id` и `closed_barrier_version` | Связывают одну плановую процедуру с исходным переходом в Quiescing. Версия этого барьера неизменна при последующих стадиях; текущий `gate_version` продолжает расти. |
| `scope_set_version` | Версия authoritative набора связанных областей, а не список от caller. Изменение состава инвалидирует подготовленный manifest/certificate и требует повторной проверки полноты. Активация новой области во время паузы запрещена; инертная запись метаданных не даёт права dispatch. |
| `roster_version` | Монотонный CAS удостоверенного roster физического кластера. Подготовка, marker, manifest/certificate связывают exact версию; смена под тем же gate lock инвалидирует прежние bindings. Это часть существующего основания «поколение инвалидировано», без нового вида refusal. |
| `cluster_generation` | Инкарнация, объявленная платформой по К22, отдельно от admission/claim/roster generations. UID/TLS — обязательные проверки, но не источник поколения. Новое поколение закрывает gate, требует новой квалификации и перепроверки всех активных привязок. |
| `marker_tail` | Транзакционный номер последнего committed marker данного кластера. Выдаётся под общим gate lock и сохраняется вместе с marker. Это не sequence, timestamp или `MAX` из старого snapshot. При rollback номер не становится подтверждённым marker. |
| `DispatchMarker` | Неизменяемая запись exact физического запроса: store/cluster/scope, Operation/Effect/Attempt, worker/claim epoch, Plan/command/body/target/route bindings, Guard/reservation refs и их версии, gate version/admission epoch, roster_version/cluster_generation, marker number. Caller не подменяет эти связи новым body. |
| `DispatchUse` | Отдельная проекция и append-only use journal для exact marker: `Unused → UseAuthorized` либо `Unused → Refused`. Обратных переходов нет. Marker/body и первоначальный `may_have_been_sent` не переписываются. Отсутствующий/повреждённый журнал не считается Unused. |
| `use_ledger_version` | Монотонная версия use journal кластера; consume/refusal и эта версия коммитятся под общим gate lock. Manifest/certificate проверяют её наряду с marker cutoff, scope и proof версиями. |
| `NeverAuthorizedProof` | Store-производное основание для marker с окончательным Refused, полным журналом и ни одним выданным UseAuthorized. Связывает marker/command/scope/generations и event/version отказа. Доказывает неотправку только при обязательном одноразовом PEP/transport без обходных writers; не доказывает результат других запросов или непрерывность профиля. |
| `ChangeJournal` | Append-only история переходов, payload bindings, actor/proof refs и результатов. Успешный переход и проекция gate коммитятся вместе. Повтор запроса не создаёт второй переход. |
| `Incident` | Удостоверенное наблюдение утраты основания с консервативным интервалом и областью. Имеет собственную историю; не переписывает verdict Attempt. Непрояснённый incident запрещает обычный resume. |
| `GenerationRecheck` | Append-only задание классификации после объявленного нового поколения для уже потреблённого marker: UNKNOWN при сохранённом UseAuthorized, marker, hold и прежних свидетельствах/verdicts. Это не отмена permit и не новый Attempt verdict, полученный из одного сообщения платформы. |

Все версии проверяются на диапазон/переполнение; невозможность выдать новое
поколение означает отказ, а не обнуление. `WorkerID/Epoch` из `AttemptKey`
остаются утверждениями caller: adapter отдельно проверяет аутентификацию,
точного holder, актуальный claim epoch и неистёкший lease при записи.
Lease expiry не открывает gate и не удаляет marker.

Команда, Guard и marker связываются с **тем поколением Open**, в котором
они подготовлены. Нельзя взять старый `Reserved`/Plan/Effect/command и
«освежить» в нём только gate version после reopen. Нужен допустимый новый
Plan/Effect/Guard цикл по актуальному профилю; история остаётся прежней.

## 4. Входы портов и граница полномочий

Имена операций ниже — проект интерфейса. Для marker/consume/refusal/close/abort
и чтения добавлены отдельные Go-декларации без runtime adapter или wiring.
Membership, incident, B3 release и обычные advance/resume пока не объявлены;
доступный runtime до готовности зависимостей не создаётся.

| Операция | Кто вызывает и что разрешается |
|---|---|
| `LoadGate` | Аутентифицированный Controller/Executor или change coordinator читает точную область. Detached snapshot не является capability. Чтение не создаёт gate, не продлевает lease и не открывает dispatch. |
| `CloseForChange` | Сервис принимает аутентифицированный change request от platform principal вне runtime A′, закрепляет `change_id`, область, P0/P1 и ожидаемые версии. В одной транзакции устанавливает Quiescing и closure checkpoint. Данные actor в DTO не заменяют полномочия. |
| `CommitDispatch` | Executor просит marker для exact существующего Attempt, с expected Operation/Effect/claim/gate/profile versions и ссылками на сохранённые Guard/command/reservation. Store сам разрешает связи и выводит переход из журнала. Caller не передаёт готовый aggregate, новый body, `allowed=true` или право игнорировать hold. |
| `ConsumeDispatchUse` | PEP в транзакции под gate/marker locks повторяет authoritative use-site проверки и ровно один раз переводит Unused в UseAuthorized. Только свежий положительный результат подтверждённого consume передаёт управление одному вызову transport. Повтор, включая тот же request ID, restart и потерю ответа, не выдаёт разрешение снова. |
| `RefuseUnusedDispatch` | Уполномоченный coordinator/drainer окончательно блокирует exact Unused marker после закрытия/инвалидации его поколения **либо вытеснения его claim текущим более новым epoch** и сохраняет NeverAuthorizedProof. Истечение lease само по себе не является вытеснением. Executor не может своим сообщением обратить UseAuthorized в Refused. Процедура не требует живого lease исчезнувшего worker и не присваивает coordinator его полномочия. |
| `CommitB3Release` | Будущий release use-case использует собственные принятые proof/hold/CAS правила и дополнительно проверяет актуальный Open под тем же gate lock. Пока B3 выключен, операция недоступна. Gate не является достаточным основанием release. |
| `SuspendUntrusted` | К24: отдельный authenticated suspend-only principal компонента A′ сохраняет типизированное mismatch observation и закрывает текущий gate атомарно. У него нет прав на roster, membership, dispatch, Abort/Resume или qualification. Старый snapshot не теряет observation по CAS gate version; данные actor в DTO не дают полномочий. |
| `ChangeMembership` | Авторизованный registration/lifecycle use-case под общим parent lock разрешает exact physical cluster, меняет membership и scope_set_version вместе. Активация требует текущего Open/generation и readiness; в паузе разрешены только инертные записи без права I/O. |
| `AbortChange` | Уполномоченный coordinator отменяет exact change до выдачи platform change permit, при подтверждённом неизменном P0 и без incident. По текущему CAS возвращает Open(P0) с новыми gate/admission generations, сохраняя late-set/hold. Completion всех поздних запросов для такой отмены не требуется (§7). |
| `AdvanceChange` / `Resume` | Только coordinator обычной процедуры, при надлежащих платформенных полномочиях и независимо проверенных основаниях, совершает exact CAS по текущей стадии/change/версиям. Не публичный `SetOpen(bool)` и не обход SuspendedUntrusted. Пока verifier и readiness не реализованы, runtime-пути resume нет. |

Непосредственные изменения таблиц gate/marker/use/hold/journal закрыты grants.
Отдельно ограничиваются вызовы SQL routines; possession строки `WorkerID`
или подставленного `principal_ref` не предоставляет роль. SECURITY DEFINER,
search_path, ownership и запрет обходных DML требуют собственной SQL-приёмки.
Runtime A′ не получает право менять admission-объекты (К16). К17 отложен.

Успех записи означает durable commit. Известный CAS/closed/authority отказ
не создаёт marker или побочный переход. **Явный результат Refused** — отдельный
подтверждённый запрет с durable use event, не обычная ошибка и не разрешение I/O.
Потеря ответа на COMMIT даёт
**неподтверждённый результат**, а не доказанный rollback. Caller выполняет
authoritative read/reconciliation, без blind retry или I/O. При ошибке
чтения порт возвращает ошибку и нулевой snapshot/receipt, не кешированный grant.

Idempotency связывает operation/request ID с полным immutable payload и
областью. Точное повторение подтверждённого change request возвращает
сохранённый receipt без нового перехода; другой payload под тем же ID
отвергается. Старый receipt описывает прошлый commit и не удостоверяет
текущее состояние Open. Другая процедура не перезаписывает активный change.
Marker receipt также не даёт права повторно отправить запрос после restart.
В отличие от receipt change request, положительное разрешение consume
**не воспроизводится идемпотентным replay**. Чтение сохранённого UseAuthorized
после неясного commit помогает классификации, но не возвращает право отправки.

## 5. Атомарный порядок и закрытие против marker

Первый, намеренно простой вариант: marker, consume/refusal, close, B3 release,
incident, переходы change/abort и **регистрация/активация/membership change**
ControlDomain/Placement/Coordination
берут **один exclusive row lock общего gate** и удерживают до конца транзакции.
Это сериализует короткие marker/release транзакции одного кластера и имеет
цену по throughput. I/O и криптографические сетевые вызовы под lock не идут.
Общие/shared locks и более сложный барьер — отдельная оптимизация после
доказательства тех же случаев, не предпосылка первой схемы.

Единый порядок для затронутых строк: store identity/physical-cluster binding →
cluster gate → membership/scope/claim → Operation → Effect/Attempt →
marker/use → hold/reservation и journal records
в детерминированном порядке ключей. Метод может пропустить ненужный уровень,
но не брать gate после удержания дочерней строки. Нельзя сначала запереть
Operation в одном пути, а затем ждать gate, пока close идёт в обратном порядке.
Изменения lifecycle/claim/версий, влияющие на eligibility, сериализуются
с проверяемыми строками; их полный lock map предстоит проверить в схеме.
Membership change берёт тот же parent **до** регистрации/активации дочерней
строки. Порядок close/activation определяется этим lock: activation до close
входит в его scope checkpoint; после close она отказывает. После reopen
новая activation требует актуального поколения и повышает scope_set_version.

Предварительно разрешить placement → cluster можно без lock, но после взятия
gate нужно заново проверить authoritative связь и все дочерние версии.
Несовпадение даёт отказ/новое чтение без автоматической подстановки другого
gate. Все читающие разрешение операции используют authoritative primary и
свежую транзакцию, не replica/cache и не старый MVCC snapshot.

### Транзакция marker

1. Проверить pinned store, взять gate lock и перечитать текущую запись.
2. Потребовать Open, exact gate/admission versions и пригодный профиль без
   incident. Проверить полную scoped связь и аутентифицированного current
   holder/epoch с действующим lease; Operation/Effect CAS и eligibility.
3. Под соответствующими locks перепроверить неизменяемые Plan/intent/command,
   exact target/route, Guard и reservation, artifact/release/trust/clock gates,
   допустимый hold и профиль. Gate дополняет их, не заменяет. Отказ до marker
   не выдумывает перехода FSM и не оставляет частичных reservation/hold изменений.
   Проверить и сохранить текущие roster_version и cluster_generation из
   исходной подготовки; подстановка новой версии в старую команду запрещена.
4. Вывести `DispatchCommitted`, записать один marker с DispatchUse=Unused,
   начальный use event и следующий `marker_tail`,
   связанный dispatch journal/projection и требуемый hold/budget transition
   **в той же транзакции**. Существующая reservation может быть создана раньше
   по Guard-протоколу; она не резервируется и не расходуется второй раз.
5. Только после подтверждённого durable commit передать управление PEP.
   До этого нет внешнего I/O. После неясного commit — только reconciliation.

### Транзакция закрытия

1. Удостоверить platform request, взять тот же lock и перепроверить expected
   store/cluster/P0/gate/admission versions, stage и отсутствие incident.
2. Атомарно сохранить change request, Quiescing, новую gate version,
   `closed_barrier_version`, текущие `marker_tail=T`/`scope_set_version`
   и append-only closure event. P0 пока остаётся действующим.
3. Вернуть durable receipt. Неясный commit не считается подтверждённым
   Quiescing, а plain rollback не объявляется успешным закрытием кластера.

Обе транзакции сериализуются общим lock, удерживаемым до commit:

- **Marker первым:** close ждёт его окончания. Успешный marker имеет номер
  не больше T и включается в проверку полноты; его последующий I/O ещё возможен.
- **Close первым:** marker после ожидания видит закрытую актуальную запись
  или получает ошибку сериализации, не разрешение из прежнего snapshot.
  Нет marker, dispatch journal/budget перехода или I/O этой попытки commit.
- **Release начал раньше:** прежнее чтение Open недостаточно. Gate lock и
  повторная проверка в release-транзакции дают тот же порядок: release до
  барьера либо отказ после него, без снятия другого hold.

`marker_tail=T` — граница committed журнала, не proof завершения.
Набор строится по **всей сохраняемой истории** кластера до T, включая старые
profile epochs, terminal/released Attempt и прежних holder. Исключение записи
требует собственного проверенного основания завершения и невозможности
новой отправки; текущий hold или verdict не заменяют такое основание.

## 6. Потребление разрешения PEP и proof неотправки

Читающего `CheckDispatchUse` из ред. 1 **недостаточно**: тот же holder с тем
же epoch/lease мог повторить его после crash и получить второе разрешение.
В ред. 2 его заменяет изменяющая транзакция `ConsumeDispatchUse`:

1. PEP берёт общий gate lock, затем необходимые scope/claim/Attempt/marker/use
   locks в порядке §5. Проверяет exact authenticated key, полную историю use,
   authoritative Open, exact gate/admission generations, актуальные claim/lease,
   marker/command/target/route и остальные обязательные use-site основания.
   В этой же критической секции сравнить **сохранённые в marker**
   roster_version и cluster_generation с текущим gate/регистрацией.
   Предварительное чтение версии вне lock недостаточно.
2. Разрешение возможно только из **Unused**. В той же транзакции сохраняются
   `Unused → UseAuthorized`, exact invocation/marker bindings, use event и новая
   use_ledger_version. Только после подтверждённого commit свежий положительный
   результат передаётся одному текущему вызову transport. До этого I/O нет.
3. **UseAuthorized и Refused никогда не выдают разрешение снова** — ни другому
   worker, ни тому же holder/epoch, ни exact повтору invocation ID. Результат
   старого consume нельзя восстановить из journal как новое право I/O.
4. При закрытом gate, отменённом поколении либо вытесненном claim marker
   (authoritative более новый claim epoch в той же exact области)
   аутентифицированный caller
   с правом окончательной блокировки может вместо разрешения сохранить
   `Unused → Refused` и typed результат Refused. Ошибка авторизации, неполная
   история, недоступность БД или потеря ответа не считаются таким результатом.
   Если Executor не имеет нужных write-полномочий (например, lease истёк),
   `RefuseUnusedDispatch` выполняет coordinator/drainer со **своей** scoped ролью.

`RefuseUnusedDispatch` берёт те же locks и подтверждает, что старое поколение
закрыто/инвалидировано **либо claim marker вытеснен более новым по протоколу
claim**, а marker всё ещё Unused. Вытеснение проверяется под тем же parent и
claim lock, что consume: пропавшая строка claim, expiry, слово нового worker или
ошибка чтения не считаются достаточными. Инвалидированное поколение включает
несовпадение roster_version или cluster_generation. При Open, всех прежних
актуальных поколениях и текущем claim
такой отказ запрещён. Поэтому после close или failover не нужно
ждать возвращения каждого worker: coordinator может окончательно заблокировать
его неиспользованные markers. Событие, use state, proof и use_ledger_version
коммитятся вместе. Для UseAuthorized такое преобразование запрещено, даже
если Executor утверждает, что до сети не дошёл. Повтор Refused возвращает
историческое основание отказа, никогда разрешение; старый proof не применим
к другому marker или к иной/восстановленной неполной истории store.

Запрос refusal содержит exact marker, без ожидаемой версии общего ledger от
caller. Под lock store атомарно сравнивает его use state с Unused, проверяет
инвалидацию и сам назначает следующий cluster use_ledger_version. Изменения
соседнего scope не заставляют drainer повторять предварительное чтение для
этого marker. Другой consume/refusal того же marker всё равно сериализован;
UseAuthorized запрещает отказ, Refused допускает только исторический proof.

Это даёт две сериализованные трассы consume против close/refusal:

- Consume первым: UseAuthorized уже существует; close не превращает его
  в Refused. Даже crash до реального I/O оставляет потенциально поздний запрос,
  пока нет отдельного достаточного completion proof.
- Close/refusal первым: consume не получает разрешение. Durable Refused
  доказывает, что разрешения не было и уже не будет. `NeverAuthorizedProof`
  служит store-производным основанием неотправки/завершения **этого** запроса
  в будущем typed B09/classifier; не требует выдуманного ответа apiserver.

Refused — состояние разрешения dispatch, **не** новое терминальное состояние
Attempt. Прежний marker и `may_have_been_sent` сохраняются. Классификатор может
использовать typed proof только по своему отдельно проверенному протоколу
finalization/release; сама запись Refused не снимает hold и не назначает verdict.
Для обычного drain certificate по-прежнему нужна и непрерывность P0.

При потере ответа на consume commit I/O запрещён. Authoritative reload
UseAuthorized подтверждает расход разрешения, а не возможность дослать запрос.
Состояние остаётся консервативным даже если сеть фактически не использовалась.
Отсутствие разрешения доказывает только полный durable Refused journal;
timeout, строка Executor, Unused из старого snapshot и отсутствие receipt
такого proof не дают. Driver/RPC не может скрыто повторять consuming call.

Между успешным consume/последним PEP и сетью процесс всё ещё может остановиться:

| Место остановки A | Что делает close и как учитывается A |
|---|---|
| До marker | Поздний commit со старой версией запрещён, включая после reopen. Без собственного marker нет разрешённого I/O. |
| После marker, до consume | Gate закрывает выдачу разрешения; drainer сохраняет Refused/NeverAuthorizedProof. Запись входит в полный manifest с этим основанием, а не исчезает по фильтру state. |
| После consume, до/во время I/O | UseAuthorized остаётся потенциально поздним. Close, отказ последующей проверки или crash не доказывают неотправку. Для смены P0→P1 нужно достаточное completion proof. |
| После reopen P1 или отмены в P0, со старой командой | Consume отклоняет старые поколения; UseAuthorized/Refused не потребляются повторно. Для уже полученного до close разрешения действует предыдущая строка. |

Store обеспечивает **не более одной выдачи разрешения**, не exactly-once
HTTP и не защиту от полностью захваченного PEP с записью в Kubernetes.
Trusted transport обязан использовать свежий результат consume для одного
физического вызова, без внутреннего retry, redirect/fallback, сохранения
положительного результата в очередь или его повторного использования.
При restart начинается классификация, а не воспроизведение старого permit.
Такая дисциплина подлежит отдельным PEP/transport тестам; одного CAS в БД
недостаточно, если адаптер сам дублирует I/O после одного разрешения.
Отсутствие обходных writers остаётся явной предпосылкой первого профиля.

Наблюдение, чтение истории, сбор completion proof и запись классификации
могут продолжаться при закрытом gate по своим полномочиям. Они не создают
разрешения marker/B3 release. Incident сохраняет существующие hold; certificate
сам не освобождает их и не переписывает terminal verdict.

### К23: смена roster против consume

Платформенный принципал, отдельный от всех рабочих ролей, удостоверяет те же
экземпляры apiserver и отсутствие перезапуска по RG-06. Только при этом
лёгкий путь меняет полный roster с CAS по прежней roster_version под общим
gate lock, атомарно повышая версию и записывая actor/basis/digest в журнал.
Связанные manifest/certificate прежней версии неприменимы, в том числе в
Draining. Новый маршрут не подставляется в старый marker или выданный permit.
При смене backend/перезапуске либо отсутствии доказательств — К20/К19.

- Roster первым: consume после ожидания видит новую версию и отказывает;
  отдельный drainer оформляет старый Unused как Refused по существующему
  основанию инвалидированного поколения. До этого он также не потребляется.
- Consume первым: смена roster ждёт его COMMIT. UseAuthorized остаётся
  потенциально поздним; Refused для него запрещён. Старый маршрут по RG-05
  нельзя отдать другой регистрации до завершения late-set.

Смена roster не обязана закрывать Open при выполненных условиях лёгкого пути.
Свежая работа требует новой подготовки/Guard/route bindings. SQL conformance
хранит утверждение доверенной платформы; запись basis не реализует сетевой
verifier тождества backend, TLS или непрерывности.

### К22: mismatch и объявленное новое поколение

Несовпадение UID kube-system, TLS или поколения с регистрацией поступает
через уполномоченного detector/coordinator в `SuspendUntrusted`. Под тем же
parent lock сохраняется incident и закрывается **текущий** gate; старый
snapshot detector не отбрасывает свидетельство по устаревшему CAS. Нет
тихой перерегистрации, автоматического resume или признания старой readiness.

Объявленное платформой новое поколение — отдельная операция с CAS по старой
инкарнации. Атомарно сохраняются объявление и закрытый gate, повышаются
cluster_generation и gate_version, снимается применимость прежней квалификации,
все активные привязки кластера помечаются для перепроверки. Существующий
incident сохраняется; новая инкарнация сама его не разрешает.

Каждый Unused старой инкарнации получает Refused с полным journal/proof,
каждый потреблённый — UNKNOWN на классификацию, **с сохранением UseAuthorized**,
marker, hold, reservation и исторических свидетельств/verdicts. Уже выданный
permit физически не отзывается и остаётся в late-set. Объявление не даёт
completion proof, не освобождает адрес по RG-05 и не разрешает повтор команды.
Новая квалификация и recovery остаются отдельными процедурами; их отсутствие
оставляет gate закрытым. Пересоздание требует нового UUID регистрации.
Необъявленное восстановление etcd первый профиль не обнаруживает.

### К24: отдельное право приостановки

Компонент, заметивший UID/TLS/incarnation mismatch, отказывает собственному
новому защищённому I/O **до** подтверждения SQL suspend. Отдельный LOGIN
с purpose suspender имеет ровно один API EXECUTE и exact store/cluster grant.
Ни group membership, ни actor/WorkerID из payload не заменяют SESSION_USER
и регистрацию полномочия. Purpose platform не даёт suspend; platform сохраняет
процедуры обслуживания К20/К23, но suspend-only principal не открывает gate.
Совмещение registrar/drainer внутри platform этим срезом не разрешается заново.

Вход: версия observation, PhysicalClusterID, credential-free endpoint,
ожидаемые и наблюдённые UID kube-system/SPKI/incarnation, время и ссылка на
сессию. В SQL observation-v1 — структурно проверяемый JSON, не флаг mismatch.
Значения, недоступные при TLS failure, явно null с непустым описанием ошибки;
это неопределённость, а не выдуманный UID. Ожидаемые поля — прежний удостоверенный
snapshot caller. SQL-ядро не реализует registry/TLS verifier и не подтверждает
правдивость report; злонамеренный detector может вызвать DoS, принятый К24.

Под общим exclusive parent lock сохраняются observation/actor/receipt и
SuspendedUntrusted, повышается gate_version, снимается квалификация и ставится
recheck. Admission/roster/incarnation, marker/use/hold не переписываются.
Gate-version CAS, age cutoff или сверка старого snapshot с текущим поколением
не могут отбросить mismatch. Timestamp хранится как наблюдение caller;
доказанной clock freshness нет. Повтор exact request возвращает исторический
receipt, новое observation добавляет incident и сохраняет первый active ref.

55P03/неясный COMMIT не означают, что cluster-wide gate уже закрыт. Caller
надёжно хранит exact pending request/payload и повторяет до confirmed receipt;
его собственный PEP уже отказал. Никакой replay consume или физического
Kubernetes I/O такой повтор не разрешает. При consume первым прежний permit
остаётся late; suspend первым запрещает новый consume. Recovery открывает gate
только по отдельным platform qualification правилам; такого API здесь нет.
Полные detector/PEP/durable queue остаются TARGET.

## 7. Стадии certificate и защита от replay

`gate_version` меняется между стадиями. Нельзя потребовать равенства одной
certificate version всем будущим состояниям, либо принимать её без учёта
цепочки переходов. Проект связывает разные роли явно:

1. `Quiescing → Draining` фиксирует полный manifest/checkpoint; gate закрыт.
   Изменение охвата, новая информация о запросе или утрата основания
   инвалидируют подготовленный результат; пропуск не считается пустым набором.
   В manifest включены и Refused с проверенным NeverAuthorizedProof;
   проверяется актуальная use_ledger_version, не только marker_tail.
2. `Draining → Drained` проверяет актуальные scope/journal/verification
   bindings, completion **и** непрерывность от самого раннего затронутого
   marker до Drained. Certificate связывает `change_id`, cluster/store,
   immutable closure barrier, manifest/proof/continuity digests и **выходную**
   `drained_gate_version`. Запись certificate и переход атомарны.
3. `Drained → Changing` потребляет certificate только при current gate version,
   равной его `drained_gate_version`, для того же change и checkpoint, без
   incident/invalidation и с актуальным доверием. Переход сохраняет ссылку
   на использованный certificate и выдаёт platform change permit, связанный
   с этим переходом. **До committed Changing interlock не выдаёт разрешения
   ни на одну мутацию admission**, даже по сохранённому certificate.
   Permit охватывает одну процедуру (возможно, несколько её API операций),
   не новую произвольную смену; его повтор не открывает вторую процедуру.
4. `Changing → Validated(P1)` сохраняет final readiness для полного
   удостоверенного backend/route roster. Его epoch/состав, зависимости,
   К15/AR-02, К18 и проверки классификации должны оставаться актуальными.
5. `Validated(P1) → Open(P1)` — отдельный CAS по **текущей** Validated version
   и той же непрерывной истории change. Требуются применимость сохранённых
   оснований, отсутствие incident и актуальная readiness. Увеличиваются gate
   version и admission epoch. B3 остаётся выключенным до своих gates.

Signature/verifier выполняются в надлежащей независимой границе; store
проверяет exact immutable bindings и актуальные authoritative trust/version
условия при commit. Внешняя проверка до транзакции требует защиты от смены
trust/объекта до commit, а не передачи `proof_valid=true`. Issuer/purpose,
формат, clock B13, отзыв и use-site revalidation пока не реализованы.
Обычный certificate при неизвестной непрерывности не выдаётся: допустим
лишь completion manifest, не подтверждающий прошлые записи.

`SuspendUntrusted` сериализуется тем же gate lock и повышает версию, включая
incident во время Drained/Changing/Validated. Старые receipts/certificates
остаются историей и перестают разрешать обычные переходы. Detector не может
обещать обнаружить скрытую смену, которой не наблюдает. При недоступной БД
он прекращает собственные новые действия, но не сообщает об успешно
выполненном durable закрытии всех replicas.

### Отмена до изменения профиля: AbortChange → Open(P0)

К20 блокирует **смену admission** при незавершённых поздних запросах, но не
требует бессрочного прекращения всей работы из-за отменённой смены.
`AbortChange` — явный управляемый переход отмены, не автоматический timeout:

1. Coordinator аутентифицирован и уполномочен отменить exact change; store,
   PhysicalClusterID, change_id, expected current gate/admission versions,
   scope/use/trust/readiness bindings проверяются под общим gate lock.
2. Текущая стадия — Quiescing, Draining или Drained; **Changing ещё не было**,
   platform change permit никогда не выдавался. В истории нет incident,
   неразобранной утраты основания или иной попытки сменить эффективный профиль.
   Проверяется immutable история exact change_id, а не только текущая проекция
   стадии. Регресс/повреждение проекции не стирает committed Changing и не
   восстанавливает право abort (GR-02).
3. Независимо подтверждены текущая пригодность P0, полный актуальный roster
   и непрерывность эффективного P0 **через весь интервал паузы до abort commit**,
   с актуальным доверием и применимыми К15/AR-02, К18. Основание до close
   также должно оставаться достаточным для затронутых старых запросов;
   укороченная statement не исправляет прежний пробел. Равные digest, слово
   оператора `profile_unchanged` и отсутствие наблюдаемого drift недостаточны.
   Верификация/commit защищены теми же правилами binding/invalidation, что §7.
4. Атомарно записываются change=Aborted, invalidation его certificates,
   Open(P0) и новые gate_version/**admission_epoch**, даже при том же P0 digest.
   Основание пригодности P0 явно связывается с выходным epoch; старый grant
   не копируется. Pending P1 не становится active, инертные новые области
   не активируются без отдельного ChangeMembership/readiness. Exact повтор возвращает прошлый receipt
   без нового перехода; stale ID/CAS не отменяют следующую процедуру.
5. Все markers/use records, их поколения, late-set, hold, reservation/budget
   история и verdict сохраняются. Непотреблённые старые markers навсегда
   лишены права consume и могут быть оформлены Refused по closure event;
   потреблённые по-прежнему требуют классификации/completion. Не нужно ждать
   их завершения **для отмены без смены P0**, но запрещено очищать UNKNOWN,
   освобождать hold, повторять команды или выдавать drain certificate без proof.
   Новые циклы получают свои Plan/Effect/Guard и подчиняются всем текущим hold.
   B3 остаётся выключен до своей самостоятельной приёмки.

Abort конкурирует с `Drained → Changing` под одним gate lock. Abort первым
инвалидирует certificate и не допускает platform permit; Changing первым
делает обычный abort невозможным, даже если платформа говорит, что ещё не
успела записать. Это закрывает гонку между отменой и началом реальной смены.
Оставшиеся уже выданные dispatch permits могут дойти под **неизменным P0**;
их учёт не теряется. Без достаточной непрерывности либо при incident никакого
abort-open нет. После Changing нужна обычная квалификация/возобновление либо
отдельная recovery, а не притворная отмена. Если P0 в действительности
менялся, это incident по К19; восстановленный digest не разрешает AbortChange.

Restart, повтор запроса, ошибка/rollback платформы или совпавший fingerprint
сами по себе не открывают gate. Recovery C5/Q6 после incident остаётся отдельным
непринятым протоколом; AbortChange и обычный resume его не подменяют.

## 8. Restart, crash и целостность store

Обычный restart использует сохранённый authoritative gate/journal. Нет
startup default `open`, создания отсутствующей строки или снятия incident.
Новая worker claim не меняет gate. Утрата lease разрешает только те чтения,
которые уже допускает `AttemptStore`, а не запись/отправку старым epoch.

Fault до commit оставляет согласованный rollback; fault после commit может
потерять ответ, сохранив весь переход. Gate/journal, marker/use/hold и бюджеты
проверяются на атомарность каждого своего перехода. Ни один ambiguous outcome
не разрешает caller додумать marker, повторить I/O или открыть gate.
После consume crash не сбрасывает UseAuthorized в Unused, в том числе при
том же неистёкшем claim. Refused также окончателен. Исторический положительный
receipt не восстанавливается startup-путём как право I/O.

Восстановление БД из старого backup — **не обычный restart**. Самосогласованные
старые UUID/version/gate/journal не доказывают, что после backup не было
отправок. Один `StoreIdentity` также не обнаруживает такой rollback. Без
внешнего достаточного основания полноты/непрерывности и утверждённой recovery
процедуры возобновление запрещено. Этот gate не обеспечивает автоматическое
обнаружение rollback или fencing старого primary.

Поддерживаемая топология PostgreSQL должна сохранять один authoritative
порядок и подтверждённые durable commits; независимые writable primaries,
устаревшие replica reads или потеря подтверждённых markers при failover
нарушают предпосылку. Точные настройки durability/failover, restore interlock
и миграционные grants ещё подлежат отдельному проектированию и live-проверке.

## 9. Отрицательная приёмка будущей реализации

Все строки **NOT RUN**. Это oracle/управляемая трасса, а не результат модели
или работающей БД. В concurrency-тестах применяются явные barriers и две
независимые DB sessions, без выводов о порядке по `sleep`. Каждый мутант
должен отдельно нарушить oracle; штатная модель не доказывает SQL.

| ID | Трасса | Oracle / намеренная поломка | Требуемый слой |
|---|---|---|---|
| DG-01 | M удерживает gate lock; C начинает close; M коммитится; C продолжает. | C включает marker M в cutoff/late-set. Мутант снимает lock до marker commit или фиксирует cutoff раньше ожидания. | PostgreSQL, AC-01 |
| DG-02 | M прочитал Open; C закрывает и коммитится; M начинает marker commit. | Отказ, нет новых marker/journal/budget/hold изменений и I/O. Мутант доверяет snapshot перед транзакцией. | PostgreSQL + application, AC-01 |
| DG-03 | B3 release прочитал Open/hold; close коммитится перед release. Отдельно release получает lock первым. | После close hold не освобождается; до close допустим только собственный typed/CAS release. Мутант проверяет gate только в dispatch. | PostgreSQL; B3 off-ветка, затем B3-05/06 |
| DG-04 | Регистрация/активация Placement, ControlDomain или Coordination конкурирует с close в обеих очерёдностях; отдельно activation после reopen. | Один parent lock, атомарный scope_set_version; activation до close входит в checkpoint, после close запрещена, после reopen требует нового поколения. Мутант регистрирует/активирует без gate lock либо закрывает лишь старый список областей. | PostgreSQL membership race |
| DG-05 | Gate физического A закрыт; его два разрешённых адреса имеют разные endpoint+CA assertions; работа B в другом физическом кластере; отдельно неизвестный endpoint A. | Оба разрешённых адреса A используют один PhysicalClusterID/gate; неизвестный endpoint отвергнут; B не закрыт паузой A. Мутант использует raw target.clusterIdentity/API URL как ключ или общий флаг для A/B. | Boundary/model + PostgreSQL |
| DG-06 | Чужой store UUID/schema/canonicalization, подменённая cluster/scope связь, отсутствующий gate. | Отказ с нулевым receipt, никаких auto-create/upsert-open. Мутант проверяет только UUID или доверяет cluster caller. | Port contract + grants |
| DG-07 | Worker A читает Reserved; holder заменяется на B/epoch+1; A коммитит marker. Отдельно lease A истёк без смены holder. | Оба write/PEP запрещены; историческое чтение exact текущего ключа при expiry само ничего не разрешает. Мутант проверяет gate, но забывает claim/lease. | PostgreSQL + PEP, B3-07 |
| DG-08 | Тот же holder, но устарели Operation/Effect/gate/admission versions; caller подставляет новые refs/body. | Отказ без «освежения» старой команды или изменения immutable истории. Мутант проверяет только один epoch либо заменяет command body. | Application + PostgreSQL |
| DG-09 | Crash до/после close commit и потеря COMMIT response; restart/new holder. | Подтверждённый close устойчив; неизвестный исход читается заново. Нет startup Open или blind повторного перехода. Мутант держит gate в памяти/включает при старте. | PostgreSQL fault/reconnect |
| DG-10 | Fault на каждом шаге marker/journal/hold/budget commit, включая потерю ответа. | Всё вместе либо ничего; до confirmed commit нет I/O, ambiguous commit не ресендится. Мутант пишет hold второй транзакцией/отправляет раньше commit. | PostgreSQL + application, B3-08 |
| DG-11 | A заморожен после marker, до consume; close, Refused и затем допустимый reopen P1; A возобновляется. | Consume отклоняет старые поколения/Refused даже при одинаковом digest P0/P1. Marker/hold не удаляются по слову A. Мутант сравнивает только `is_open`/digest. | PEP barriers, AC-07 |
| DG-12 | A заморожен после успешного PEP; close; A продолжает I/O. | Применение A ещё допустимо моделью; до его completion proof нет смены профиля. Мутант считает close отзывом PEP или завершением A. | Transport/live barrier, AC-02/04 |
| DG-13 | A уже UseAuthorized и terminal/released, старый epoch или Operation удалена; completion proof A нет. | A остаётся в late-set, Drained запрещён; Refused задним числом невозможен. Мутант выбирает только active holds/Attempt или превращает потреблённый marker в Refused. | Journal/model + PostgreSQL, AC-02 |
| DG-14 | Ответ на один I/O получен, но транспорт может повторить те же байты после restart/redirect. | Completion/certificate запрещены до доказанного отсутствия следующей отправки. Мутант принимает receipt одной отправки за завершение всех. | Transport/B09, AC-03 |
| DG-15 | Certificate подготовлен; scope_set/use_ledger/manifest/proof/trust версия меняется до commit. | Stale CAS/bindings отвергаются, gate закрыт. Мутант принимает исходный manifest/`valid=true` без revalidation. | Verifier + PostgreSQL, AC-05 |
| DG-16 | Exact replay change ID; затем тот же ID с другим payload и два разных concurrent change ID. | Exact replay не создаёт событие; mismatch/второй owner отвергнуты; старый receipt не grant. Мутант перезаписывает payload/активный change. | PostgreSQL idempotency/concurrency |
| DG-17 | Incident в Open, Draining, Drained или Validated; detector пришёл со старой версией. | Current gate закрыт, обычные certificate/resume неприменимы, holds/verdict сохраняются. Мутант теряет incident на stale CAS или auto-open после readiness. | PostgreSQL + incident, AC-13 |
| DG-18 | DB unavailable либо PEP получает Open с read replica/старого snapshot. | Нет I/O; отсутствие DB-ответа не объявляется durable закрытием всех workers. Мутант принимает cache/replica/default Open. | PEP + PostgreSQL fault |
| DG-19 | Старый backup содержит Open и пустой ledger, после backup были markers; отдельно отсутствует gate row. | Автоматического resume/создания Open нет; нужна отдельная recovery предпосылка. Мутант считает прежний UUID или пустой ledger достаточными. | Recovery fixture; runtime gate отдельно |
| DG-20 | Профиль сменился под A и восстановлен, текущий Witness нормален, completion собран. | Только completion manifest; без исторической непрерывности обычный certificate запрещён. Мутант подменяет непрерывность Witness/двумя digest. | Specification/verifier, AC-08/14 |
| DG-21 | После Drained/Changing предъявлен прежний certificate как самостоятельный новый resume; затем обычная exact цепочка стадий. | Replay не открывает gate; законная цепочка использует текущий CAS и сохранённый closure binding. Мутант принимает любой cert version либо требует неизменной версии на всех стадиях. | Model + PostgreSQL stages |
| DG-22 | При закрытом gate читаются история/доказательства; caller пытается выдать это за release или marker. | Допустимые read/classification продолжаются без новых прав dispatch/B3 release; incident holds сохраняются. Мутант блокирует нужные reads либо добавляет обходной release. | Application/port |
| DG-23 | Runtime роль напрямую меняет gate/marker/use/hold/journal или вызывает чужую change/refusal routine, подставляя actor/worker ID. | DML/EXECUTE отказы; разрешённая routine проверяет аутентифицированную область. Мутант выдаёт прямые grants/доверяет полям DTO. | Реальные PostgreSQL roles/grants |
| DG-24 | Marker, consume/refusal, close/abort, lifecycle/claim change, release и membership change удерживают разные строки в заданных точках. | Нет инверсии lock order/частичного commit; cancellation/deadlock/serialization error не порождают I/O или autoretry. Мутант берёт gate после Operation либо проглатывает ошибку. | PostgreSQL concurrency + application |
| DG-25 | Два consume одного marker последовательно/конкурентно; затем restart с тем же holder/epoch и действующим lease; отдельно потеря ответа на первый commit и replay того же invocation ID. | Не более одного свежего положительного разрешения; UseAuthorized не сбрасывается, reload/replay не даёт нового I/O. При lost response I/O отсутствует, статус консервативен. Мутант делает consume читающим/идемпотентно возвращает permit или transport посылает два раза после одного consume. | Model/port + PostgreSQL + PEP/transport, DGR-01 |
| DG-26 | Close первым блокирует Unused, worker не возвращается; drainer сохраняет Refused/proof. Отдельно consume первым, затем close и запрос Refused; fault/неполная история/подмена proof. | В первом случае typed NeverAuthorizedProof допускает completion этой записи без ответа API, при непрерывности и полном наборе Drained достижим. Во втором UseAuthorized остаётся late, Refused запрещён. Ошибка/чужой proof не считаются неотправкой; marker/hold/verdict не стираются. Мутант требует ответ API для непотреблённого marker либо разрешает Refused после consume. | Model/port + PostgreSQL + будущий B09 verifier, DGR-02 |
| DG-27 | Abort из Quiescing/Draining/Drained при неизменном P0 и одном UseAuthorized UNKNOWN; отдельно гонка Abort/Changing, stale change ID/CAS, incident, разрыв непрерывности, старые команды после отмены. | Допустимая отмена открывает только P0 с новыми gate/admission generations, без completion всех UNKNOWN и без снятия hold/очистки late-set; новый dispatch проходит остальные gates. Abort первым инвалидирует cert/permit, Changing первым запрещает Abort. Все отрицательные варианты отказывают, старые команды не оживают. Мутант требует полный drain для отмены, открывает после Changing/incident либо очищает UNKNOWN/hold. | Model/port + PostgreSQL + verifier/interlock, DGR-02 |
| DG-28 | Gate Open, marker Unused; claim вытесняется holder/epoch+1 до consume. Обе очередности consume/failover; новый epoch того же holder; отдельно текущий живой или просто истёкший claim. | После вытеснения drainer со своими полномочиями сохраняет Refused/NeverAuthorizedProof без несвязанного close. Старый holder не потребляет marker. Если consume первым, UseAuthorized остаётся late, отказ невозможен. Expiry без вытеснения не даёт такого основания. Hold/marker/verdict сохраняются. Мутант запрещает отказ после failover либо считает expiry вытеснением. | Model/port + PostgreSQL claim/consume/refusal race, DGR-05 |

Дополнительные сценарии по решениям К22/К23:

| ID | Трасса | Oracle / намеренная поломка | Требуемый слой |
|---|---|---|---|
| DG-29 / RG-T13 | Лёгкая смена roster против consume одного marker: обе управляемые очередности под gate lock; отдельно replay/CAS и marker из старой подготовки. | Смена первой: consume отвергнут по marker.roster_version, Unused получает Refused как инвалидированное поколение. Consume первым: UseAuthorized остаётся late, смена не отзывает permit и не позволяет Refused. Старые manifest/certificate неприменимы. Мутант убирает lock или проверку версии. | PostgreSQL sessions/barriers; полный route verifier отдельно |
| DG-30 / RG-T14 | UID/TLS/поколение не совпало; отдельно платформа объявляет новую инкарнацию с Unused и UseAuthorized; обе очередности объявления/consume, fault и replay. | Mismatch → SuspendUntrusted без обычного reopen. Новая инкарнация → закрытый gate и новая квалификация, активные bindings на перепроверку, Unused → Refused, потреблённые → UNKNOWN classification при сохранённом UseAuthorized/hold/history. Старые permit не отзываются. Мутант открывает gate, оставляет квалификацию, теряет отказ/UNKNOWN или переписывает consumed. | PostgreSQL + будущие detector/registration/classifier/requalification |
| DG-31 / К24 | Отдельный suspend-only LOGIN, другой cluster и group-only principal; malformed/bare observation; старый snapshot после close/roster/generation; parent wait, consume в обеих очередностях, rollback/55P03/retry. | Единственный API suspend и exact cluster authority; observation обязателен; no gate CAS; свежая версия читается после lock; suspend первым запрещает consume, consume первым остаётся late; rollback не оставляет incident. Мутанты дают лишний EXECUTE, снимают purpose/scope/observation/lock или теряют stage/qualification/recheck. | Additive SQL kernel; detector, PEP и durable pending queue отдельно |

Evidence каждой строки: source hashes, версия слоя/БД, точные роли/session
и barrier trace, before/after gate/claim/Operation/Effect/hold/budget/journal,
outcome COMMIT, число свежих consume permits и наблюдённое число физических I/O. Нужны воспроизводимые
mutant diff и RED oracle. Ключи/credentials в evidence не сохраняются.

## 10. Порядок реализации

1. Независимо рассмотреть эту границу и litmus-трассы, особенно общий parent,
   lock map, closure/version bindings, consume/refusal и отмену в P0.
2. Узкий исполнимый срез: типы/порты и reference/conformance модель закрытия
   против marker/consume/refusal, exact key/epoch/CAS, restart и AbortChange
   с общим state fixture, включая DG-25…28.
   Начать с RED отрицательных случаев. Модель не подключается к runtime CLI
   и не реализует криптографию флагом `valid`. Начальный Open задаётся только
   явно названным test fixture, не runtime-bootstrap. Реальный resume пока закрыт.
3. Отдельный реконструированный SQL-срез с migration/grants и настоящими
   concurrent/fault тестами DG. Не использовать утраченный SQL v1 как готовую
   базу и не приписывать mutex модели SQL-сериализацию.
4. Отдельно подключить Guard/reservation/hold, PEP/однократный transport,
   B09, B13 и verifier/readiness/platform interlock. Только после их gates
   можно обсуждать runtime и включение B3. CT проверяют admission-зависимости,
   но не заменяют ни SQL, ни основание непрерывности.

Типы/порты и конечный набор model litmus-тестов вынесены в
[отдельный срез](HANDOFF-codex-dispatch-gate-model-2026-10-15.md).
Его общая память не доказывает durable state, SQL-сериализацию или верификацию
синтетических оснований fixture. Обычные advance/resume остаются закрыты.

Решение владельца повторно не требуется: механизм и цена К20 уже приняты.
Этот срез конкретизирует их для технического ревью, не ослабляя К15/AR-02,
К16, К18, К19 или отложенный К17. Runtime реализации и пройденных полных gates пока нет.
