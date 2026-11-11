# Dispatch gate: исполнимая спецификация портов

`Run(t, factory)` проверяет отдельные [gate-порты](../../internal/aprime/application/gate_ports.go)
прямыми вызовами. Импорт пакета не открывает БД и не подключает dispatch к CLI.
Единственная текущая factory — тестовая mutex-модель в `model_test.go`.
Первоначальный срез рассмотрен
[Reviewer](../../handoff/ARCHIVE.md#review-reviewer-dispatch-gate-model-2026-10-15.md): блокирующих
замечаний нет. Исправления GR-01/02 описаны в
[ответе Implementation](../../handoff/ARCHIVE.md#review-response-implementation-gate-model-gr01-gr02-2026-10-15.md)
и закрыты [независимой перепроверкой Reviewer](../../handoff/ARCHIVE.md#recheck-reviewer-dispatch-gate-model-2026-10-15.md).
Отдельная [TLA+ модель](../../formal/dispatchgate/README.md) также рассмотрена;
дополнение TR-01 с пятым witness ожидает короткой перепроверки.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py DISPATCH-GATE-RECHECK-implementation-2026-10-15-evidence --file run-mutants.py --output tmp/DISPATCH-GATE-RECHECK-implementation-2026-10-15-evidence-runner
```

Выходной каталог mutation runner должен отсутствовать. Он применяет 19 вариантов
только через временные Go overlays. Требуется зелёная база, FAIL конкретного
сценария с ожидаемой смысловой диагностикой, отсутствие build failure/data race
и неизменность hashes исходников. Исторический RED DGR-05 и итоговые результаты —
в [handoff](../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-model-2026-10-15.md).

| Случаи из спецификации | Что проверяет этот срез | Что остаётся открытым |
|---|---|---|
| DG-01/02 | Обе атомарные очередности close/marker, общий cutoff, два scope одного кластера; concurrent вызовы | Настоящий parent row lock до COMMIT, rollback/WAL, транзакционные барьеры |
| Часть DG-05/06/08 | Разделение двух PhysicalClusterID, полный store key, exact metadata/CAS/command references | Удостоверенный roster и разрешение двух endpoint в один кластер, реальная enrollment/route проверка |
| DG-07, DG-28 | Перепроверка текущего claim перед marker/consume; failover и новый epoch того же holder; Refused без close только при вытеснении | DB lease protocol, B13 trusted clock, реальные права drainer |
| Часть DG-09/10/25 | Fresh consume только один раз, concurrent/replay/reopened client, одинаковая ошибка до/после commit, нулевые receipts | Process/DB crash, сеть, подтверждение COMMIT и однократный физический transport |
| Часть DG-26 | Refused и exact proof ref, сохранение marker/hold, запрет Refused после consume, неполный и подменённый use journal | B09 verification/classification, реальные hold/budget/finalization |
| Часть DG-16/27 | Exact исторический replay, отказ после Changing/incident, новый admission epoch, сохранение late-set; abort/Changing в обеих очередностях и concurrently | Verifier, непрерывность P0, certificate/permit invalidation, platform interlock |

Это конечные litmus-сценарии. TLA+, исчерпывающий model checking, DG-03/04,
полные DG-11…24, B3 release и обычные advance/resume здесь не реализованы.
Полная приёмка всех DG, AC, CT и B3 остаётся **NOT RUN**, B3 выключен.

`Seed` явно задаёт квалифицированный Open(P0) только для теста. Runtime enrollment
по-прежнему должен начинать закрытым. `AssumeAbortBasis` привилегированно
устанавливает синтетическую immutable запись с exact bindings; это условие
модели, не `valid=true` от caller и не криптографическая проверка. Изменение
trust/use/generation делает запись неприменимой. `AssumeStage` также является
только fixture: перевод в Drained не доказывает completion/continuity.

GR-01: `DispatchRefusal` содержит exact marker без глобального ledger CAS от
caller. Store атомарно проверяет Unused/инвалидацию и сам назначает следующий
use-ledger version. Запись другого scope не делает такой запрос устаревшим.

GR-02: `AssumeStage` разрешает только forward setup: Quiescing → Draining/Drained,
Draining → Drained, Changing → Validated. `EnterChanging` сохраняет отдельную
историю ChangeStarts. Привилегированный `SetGateProjection` может испортить
проекцию без изменения этой истории; Abort всё равно обязан отказать после
Changing. Исторический журнал проверяется независимо от текущей стадии.

`Reopen` меняет client wrapper над общей памятью. InjectFault задаёт исход commit
в тесте; реальный сетевой fault не вводится. `Hold` и `ReservationWrites` —
модельные accounting assertions, Operation/Effect/Plan journal здесь не
реализован. Их настоящую атомарность надо проверить вместе с SQL adapter.
Use journal хранится и проверяется отдельно от проекции; его ошибки не
становятся доказательством неотправки. Синтетические роли разделяют клиентов
модели, но не доказывают PostgreSQL grants или caller authentication.

Ни прочитанный Open, ни marker receipt, ни повтор UseAuthorized не дают I/O.
Только свежий подтверждённый `ConsumeDispatchUse == nil` может сразу передать
управление одному вызову доверенного transport; реализация transport отсутствует.
Close не отзывает выданное разрешение, а Abort не очищает UNKNOWN/hold.

Расширение К22/К23 (roster/incarnation) проверяется отдельным
[PostgreSQL kernel](../../sql/dispatchgate/README.md): DG-29/RG-T13 и
DG-30/RG-T14 с реальными sessions/barriers. Прежняя Go reference model и
TLA+ относятся к исходному К20-срезу; roster/incarnation здесь не моделируются.
SQL-сценарии не расширяют автоматически их область доказательства.
