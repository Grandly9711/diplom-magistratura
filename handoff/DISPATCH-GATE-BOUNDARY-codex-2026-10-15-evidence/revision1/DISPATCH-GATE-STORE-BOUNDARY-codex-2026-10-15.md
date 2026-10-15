# Dispatch gate: граница authoritative store и отрицательные проверки

Дата: 15.10.2026. Автор и владелец среза: Codex. База `94e1238`.
Редакция 1. **TARGET / спецификация для независимого ревью перед реализацией.**
Приняты [ADR gate](ADR-2026-10-15-ADMISSION-CHANGE-GATE.md) и К20
[контракта ред. 5.9](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md).
Предлагаемые здесь поля, операции и порядок блокировок ещё не являются
реализованным портом или принятой миграцией PostgreSQL.

Это следующий документальный срез после
[ревью Claude](REVIEW-claude-adr-admission-change-gate-2026-10-15.md).
Он уточняет store-границу принятого
[протокола ред. 5](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md),
не заменяет AR-01…10 и не принимает фактическое основание непрерывности.
**DG-01…24, AC-01…15, CT-01…07 и B3-01…14 — NOT RUN; B3 выключен.**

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
`(externally pinned StoreIdentity, verified ClusterIdentity)`.
`StoreIdentity` означает полную существующую тройку UUID/schema/canonicalization,
а не только UUID. ClusterIdentity разрешается из доверенного cluster record;
произвольная строка запроса, kubeconfig context и API URL её не удостоверяют.
Aliases одного физического кластера разрешаются в тот же gate.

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
| `marker_tail` | Транзакционный номер последнего committed marker данного кластера. Выдаётся под общим gate lock и сохраняется вместе с marker. Это не sequence, timestamp или `MAX` из старого snapshot. При rollback номер не становится подтверждённым marker. |
| `DispatchMarker` | Неизменяемая запись exact физического запроса: store/cluster/scope, Operation/Effect/Attempt, worker/claim epoch, Plan/command/body/target/route bindings, Guard/reservation refs и их версии, gate version/admission epoch, marker number. Caller не подменяет эти связи новым body. |
| `ChangeJournal` | Append-only история переходов, payload bindings, actor/proof refs и результатов. Успешный переход и проекция gate коммитятся вместе. Повтор запроса не создаёт второй переход. |
| `Incident` | Удостоверенное наблюдение утраты основания с консервативным интервалом и областью. Имеет собственную историю; не переписывает verdict Attempt. Непрояснённый incident запрещает обычный resume. |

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

Имена операций ниже — проект интерфейса. Они не добавлены в Go как заглушки
и не должны создавать доступный runtime до готовности своих зависимостей.

| Операция | Кто вызывает и что разрешается |
|---|---|
| `LoadGate` | Аутентифицированный Controller/Executor или change coordinator читает точную область. Detached snapshot не является capability. Чтение не создаёт gate, не продлевает lease и не открывает dispatch. |
| `CloseForChange` | Сервис принимает аутентифицированный change request от platform principal вне runtime A′, закрепляет `change_id`, область, P0/P1 и ожидаемые версии. В одной транзакции устанавливает Quiescing и closure checkpoint. Данные actor в DTO не заменяют полномочия. |
| `CommitDispatch` | Executor просит marker для exact существующего Attempt, с expected Operation/Effect/claim/gate/profile versions и ссылками на сохранённые Guard/command/reservation. Store сам разрешает связи и выводит переход из журнала. Caller не передаёт готовый aggregate, новый body, `allowed=true` или право игнорировать hold. |
| `CheckDispatchUse` | PEP непосредственно перед единственным физическим I/O повторяет authoritative проверки marker, актуального Open, exact поколений, scope/claim и остальных use-site gates. Результат не является сохраняемым разрешением на будущую отправку/retry. |
| `CommitB3Release` | Будущий release use-case использует собственные принятые proof/hold/CAS правила и дополнительно проверяет актуальный Open под тем же gate lock. Пока B3 выключен, операция недоступна. Gate не является достаточным основанием release. |
| `SuspendUntrusted` | Уполномоченный detector/coordinator сохраняет incident и закрывает текущий gate атомарно. Старый snapshot detector не является поводом отбросить ещё не разобранное свидетельство: проверяется его cluster/интервал и связь с текущей историей, при неопределённости текущая работа остаётся закрытой. |
| `AdvanceChange` / `Resume` | Только coordinator обычной процедуры, при надлежащих платформенных полномочиях и независимо проверенных основаниях, совершает exact CAS по текущей стадии/change/версиям. Не публичный `SetOpen(bool)` и не обход SuspendedUntrusted. Пока verifier и readiness не реализованы, runtime-пути resume нет. |

Непосредственные изменения таблиц gate/marker/hold/journal закрыты grants.
Отдельно ограничиваются вызовы SQL routines; possession строки `WorkerID`
или подставленного `principal_ref` не предоставляет роль. SECURITY DEFINER,
search_path, ownership и запрет обходных DML требуют собственной SQL-приёмки.
Runtime A′ не получает право менять admission-объекты (К16). К17 отложен.

Успех записи означает durable commit. Известный CAS/closed/authority отказ
не создаёт marker или побочный переход. Потеря ответа на COMMIT даёт
**неподтверждённый результат**, а не доказанный rollback. Caller выполняет
authoritative read/reconciliation, без blind retry или I/O. При ошибке
чтения порт возвращает ошибку и нулевой snapshot/receipt, не кешированный grant.

Idempotency связывает operation/request ID с полным immutable payload и
областью. Точное повторение подтверждённого change request возвращает
сохранённый receipt без нового перехода; другой payload под тем же ID
отвергается. Старый receipt описывает прошлый commit и не удостоверяет
текущее состояние Open. Другая процедура не перезаписывает активный change.
Marker receipt также не даёт права повторно отправить запрос после restart.

## 5. Атомарный порядок и закрытие против marker

Первый, намеренно простой вариант: все перечисленные изменяющие операции
берут **один exclusive row lock общего gate** и удерживают до конца транзакции.
Это сериализует короткие marker/release транзакции одного кластера и имеет
цену по throughput. I/O и криптографические сетевые вызовы под lock не идут.
Общие/shared locks и более сложный барьер — отдельная оптимизация после
доказательства тех же случаев, не предпосылка первой схемы.

Единый порядок для затронутых строк: store identity → cluster gate →
scope/claim → Operation → Effect/Attempt → hold/reservation и journal records
в детерминированном порядке ключей. Метод может пропустить ненужный уровень,
но не брать gate после удержания дочерней строки. Нельзя сначала запереть
Operation в одном пути, а затем ждать gate, пока close идёт в обратном порядке.
Изменения lifecycle/claim/версий, влияющие на eligibility, сериализуются
с проверяемыми строками; их полный lock map предстоит проверить в схеме.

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
4. Вывести `DispatchCommitted`, записать один marker и следующий `marker_tail`,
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

## 6. PEP, поздний I/O и возобновление

PEP сверяет exact сохранённый marker/command, authoritative Open и те же
gate/admission generations, current scope/claim, lease и остальные use-site
основания. Closed, несовпадение, неопределённость, недоступность store,
непроверенный profile snapshot или утраченное доверие дают отказ до I/O.
Локальный успешный `LoadGate` до подготовки body не заменяет эту проверку.

Между последней проверкой и сетью процесс может остановиться. Поэтому:

| Место остановки A | Что делает close и как учитывается A |
|---|---|
| До marker | Поздний commit со старой версией запрещён, включая после reopen. Без собственного marker нет разрешённого I/O. |
| После marker, до use-site проверки | Проверка при закрытом gate отказывает. Marker остаётся; слово Executor о неотправке не назначает NO_EFFECT и не снимает hold. |
| После успешного PEP, до/во время I/O | Close не отзывает уже пройденную проверку. A остаётся потенциально поздним, даже если его worker заморожен и hold ранее released. Пока не доказано завершение всех таких физических запросов, плановая смена запрещена. |
| После reopen P1, со старой командой | Новая проверка отклоняет старую gate/admission generation. Нельзя переложить старый body в новый marker. Для уже пройденного до close PEP действует предыдущая строка: его завершение требовалось ещё до смены. |

Первый transport-профиль не допускает неучтённых автоматических retry,
redirect/fallback и повторной отправки сохранённого marker. Один marker
не является многоразовой capability. Возобновившийся процесс/новый worker
сначала классифицирует Attempt. Для сертификата недостаточно ответа на
одну отправку, если ещё возможна другая отправка тех же байтов. Реализация
одноразового dispatch и B09 proof остаётся отдельной зависимостью PEP/transport;
скалярное поле `sent=true` само это не доказывает.

Наблюдение, чтение истории, сбор completion proof и запись классификации
могут продолжаться при закрытом gate по своим полномочиям. Они не создают
разрешения marker/B3 release. Incident сохраняет существующие hold; certificate
сам не освобождает их и не переписывает terminal verdict.

## 7. Стадии certificate и защита от replay

`gate_version` меняется между стадиями. Нельзя потребовать равенства одной
certificate version всем будущим состояниям, либо принимать её без учёта
цепочки переходов. Проект связывает разные роли явно:

1. `Quiescing → Draining` фиксирует полный manifest/checkpoint; gate закрыт.
   Изменение охвата, новая информация о запросе или утрата основания
   инвалидируют подготовленный результат; пропуск не считается пустым набором.
2. `Draining → Drained` проверяет актуальные scope/journal/verification
   bindings, completion **и** непрерывность от самого раннего затронутого
   marker до Drained. Certificate связывает `change_id`, cluster/store,
   immutable closure barrier, manifest/proof/continuity digests и **выходную**
   `drained_gate_version`. Запись certificate и переход атомарны.
3. `Drained → Changing` потребляет certificate только при current gate version,
   равной его `drained_gate_version`, для того же change и checkpoint, без
   incident/invalidation и с актуальным доверием. Переход сохраняет ссылку
   на использованный certificate; его повтор не разрешает вторую смену.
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

Restart, повтор запроса, отмена change, ошибка/rollback платформы или
совпавший fingerprint не переводят gate в Open. Для отменённой смены нельзя
открыть P0 одним флагом; потребуется отдельный допустимый путь квалификации
и возобновления. После incident recovery C5/Q6 всё ещё отдельный непринятый
протокол; обычный resume им не подменяется.

## 8. Restart, crash и целостность store

Обычный restart использует сохранённый authoritative gate/journal. Нет
startup default `open`, создания отсутствующей строки или снятия incident.
Новая worker claim не меняет gate. Утрата lease разрешает только те чтения,
которые уже допускает `AttemptStore`, а не запись/отправку старым epoch.

Fault до commit оставляет согласованный rollback; fault после commit может
потерять ответ, сохранив весь переход. Gate/journal, marker/hold и бюджеты
проверяются на атомарность каждого своего перехода. Ни один ambiguous outcome
не разрешает caller додумать marker, повторить I/O или открыть gate.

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
| DG-04 | Во время close создаётся/активируется новый Placement или новый ControlDomain того же кластера. | Общий gate не обходится; активация закрытой области запрещена, состав перепроверяется. Мутант закрывает лишь сохранённый список областей. | PostgreSQL membership race |
| DG-05 | Gate A закрыт; работа B в другом кластере; отдельно alias A указывает на другой API URL. | B не закрыт паузой A; alias A не получает второй Open gate. Мутант использует глобальный флаг либо ключ API URL. | Boundary/model + PostgreSQL |
| DG-06 | Чужой store UUID/schema/canonicalization, подменённая cluster/scope связь, отсутствующий gate. | Отказ с нулевым receipt, никаких auto-create/upsert-open. Мутант проверяет только UUID или доверяет cluster caller. | Port contract + grants |
| DG-07 | Worker A читает Reserved; holder заменяется на B/epoch+1; A коммитит marker. Отдельно lease A истёк без смены holder. | Оба write/PEP запрещены; историческое чтение exact текущего ключа при expiry само ничего не разрешает. Мутант проверяет gate, но забывает claim/lease. | PostgreSQL + PEP, B3-07 |
| DG-08 | Тот же holder, но устарели Operation/Effect/gate/admission versions; caller подставляет новые refs/body. | Отказ без «освежения» старой команды или изменения immutable истории. Мутант проверяет только один epoch либо заменяет command body. | Application + PostgreSQL |
| DG-09 | Crash до/после close commit и потеря COMMIT response; restart/new holder. | Подтверждённый close устойчив; неизвестный исход читается заново. Нет startup Open или blind повторного перехода. Мутант держит gate в памяти/включает при старте. | PostgreSQL fault/reconnect |
| DG-10 | Fault на каждом шаге marker/journal/hold/budget commit, включая потерю ответа. | Всё вместе либо ничего; до confirmed commit нет I/O, ambiguous commit не ресендится. Мутант пишет hold второй транзакцией/отправляет раньше commit. | PostgreSQL + application, B3-08 |
| DG-11 | A заморожен после marker, до PEP; close и затем допустимый reopen P1; A возобновляется. | PEP отклоняет старые поколения даже при одинаковом digest P0/P1. Marker/hold не удаляются по слову A. Мутант сравнивает только `is_open`/digest. | PEP barriers, AC-07 |
| DG-12 | A заморожен после успешного PEP; close; A продолжает I/O. | Применение A ещё допустимо моделью; до его completion proof нет смены профиля. Мутант считает close отзывом PEP или завершением A. | Transport/live barrier, AC-02/04 |
| DG-13 | A terminal/released, старый epoch или Operation удалена; proof A нет. | A остаётся в late-set, Drained запрещён. Мутант выбирает только текущие active holds/Attempt. | Journal/model + PostgreSQL, AC-02 |
| DG-14 | Ответ на один I/O получен, но транспорт может повторить те же байты после restart/redirect. | Completion/certificate запрещены до доказанного отсутствия следующей отправки. Мутант принимает receipt одной отправки за завершение всех. | Transport/B09, AC-03 |
| DG-15 | Certificate подготовлен; scope_set/manifest/proof/trust версия меняется до commit. | Stale CAS/bindings отвергаются, gate закрыт. Мутант принимает исходный manifest/`valid=true` без revalidation. | Verifier + PostgreSQL, AC-05 |
| DG-16 | Exact replay change ID; затем тот же ID с другим payload и два разных concurrent change ID. | Exact replay не создаёт событие; mismatch/второй owner отвергнуты; старый receipt не grant. Мутант перезаписывает payload/активный change. | PostgreSQL idempotency/concurrency |
| DG-17 | Incident в Open, Draining, Drained или Validated; detector пришёл со старой версией. | Current gate закрыт, обычные certificate/resume неприменимы, holds/verdict сохраняются. Мутант теряет incident на stale CAS или auto-open после readiness. | PostgreSQL + incident, AC-13 |
| DG-18 | DB unavailable либо PEP получает Open с read replica/старого snapshot. | Нет I/O; отсутствие DB-ответа не объявляется durable закрытием всех workers. Мутант принимает cache/replica/default Open. | PEP + PostgreSQL fault |
| DG-19 | Старый backup содержит Open и пустой ledger, после backup были markers; отдельно отсутствует gate row. | Автоматического resume/создания Open нет; нужна отдельная recovery предпосылка. Мутант считает прежний UUID или пустой ledger достаточными. | Recovery fixture; runtime gate отдельно |
| DG-20 | Профиль сменился под A и восстановлен, текущий Witness нормален, completion собран. | Только completion manifest; без исторической непрерывности обычный certificate запрещён. Мутант подменяет непрерывность Witness/двумя digest. | Specification/verifier, AC-08/14 |
| DG-21 | После Drained/Changing предъявлен прежний certificate как самостоятельный новый resume; затем обычная exact цепочка стадий. | Replay не открывает gate; законная цепочка использует текущий CAS и сохранённый closure binding. Мутант принимает любой cert version либо требует неизменной версии на всех стадиях. | Model + PostgreSQL stages |
| DG-22 | При закрытом gate читаются история/доказательства; caller пытается выдать это за release или marker. | Допустимые read/classification продолжаются без новых прав dispatch/B3 release; incident holds сохраняются. Мутант блокирует нужные reads либо добавляет обходной release. | Application/port |
| DG-23 | Runtime роль напрямую меняет gate/marker/hold/journal или вызывает чужую change routine, подставляя actor/worker ID. | DML/EXECUTE отказы; разрешённая routine проверяет аутентифицированную область. Мутант выдаёт прямые grants/доверяет полям DTO. | Реальные PostgreSQL roles/grants |
| DG-24 | Marker, close, lifecycle/claim change, release и membership change удерживают разные строки в заданных точках. | Нет инверсии lock order/частичного commit; cancellation/deadlock/serialization error не порождают I/O или autoretry. Мутант берёт gate после Operation либо проглатывает ошибку. | PostgreSQL concurrency + application |

Evidence каждой строки: source hashes, версия слоя/БД, точные роли/session
и barrier trace, before/after gate/claim/Operation/Effect/hold/budget/journal,
outcome COMMIT и наблюдённое число физических I/O. Нужны воспроизводимые
mutant diff и RED oracle. Ключи/credentials в evidence не сохраняются.

## 10. Порядок реализации

1. Независимо рассмотреть эту границу и litmus-трассы, особенно общий parent,
   lock map, closure/version bindings и отсутствие многократного dispatch.
2. Узкий исполнимый срез: типы/порты и reference/conformance модель закрытия
   против marker, exact key/epoch/CAS и restart с общим durable state fixture.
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

Решение владельца повторно не требуется: механизм и цена К20 уже приняты.
Этот срез конкретизирует их для технического ревью, не ослабляя К15/AR-02,
К16, К18, К19 или отложенный К17. Реализации и пройденных gates пока нет.
