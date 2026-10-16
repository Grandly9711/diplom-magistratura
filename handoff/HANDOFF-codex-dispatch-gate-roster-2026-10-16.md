# SQL dispatch gate: К22/К23, RG-T13/RG-T14

Codex, 16.10.2026, `implement-a-prime`. Поручение владельца: read-only review
5.11/5.12/RG, затем собственные изменения спецификации gate/store и SQL.
**К22/К23 реализованы в ограниченном SQL conformance kernel и проверены:
38/38 сценариев, 20/20 мутантов. Независимое review Claude ещё требуется.**
Ничего не коммитил; коммиты выполняет Claude по порядку владельца.

Read-only документы сданы отдельно:
[5.11](REVIEW-codex-contract511-2026-10-16.md),
[5.12 и RG ред. 3](REVIEW-codex-contract512-registration-2026-10-16.md),
[A-16](REVIEW-codex-b08-admission8-2026-10-16.md).
Блокирующих замечаний нет; в A-16 одно подтверждённое P3 AUD8-01 к названию
метрики разведки, основной контрпример и приёмка воспроизведены.

## Изменения

- [Спецификация ред. 5](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md):
  roster_version/cluster_generation в подготовке и marker; consume проверяет
  обе версии под parent lock; прежнее «инвалидированное поколение» охватывает
  roster. Добавлены DG-29/RG-T13 и DG-30/RG-T14, правила late-set и квалификации.
- [001_gate.sql](../sql/dispatchgate/001_gate.sql): gate/preparation/marker
  несут версии; append-only use journal поддерживает consume/refusal.
  Platform-only change_roster/suspend_untrusted/announce_generation сохраняют
  cluster_events с actor/payload/receipt. UNKNOWN хранится отдельно от use
  в unknown_outcomes; scopes.needs_recheck представляет инвалидацию привязок.
- [Runner](../conformance/dispatchgate/postgresql/check.py): 17 новых сценариев
  сверх SG-среза 21/10 и 10 новых мутантов. Независимые LOGIN, явные COMMIT,
  SQLSTATE и barriers по pg_blocking_pids. Grants/history/commit-profile guards
  SG-01/02 сохранены.
- [README SQL](../sql/dispatchgate/README.md) описывает семь API и границы.
  [README модели](../conformance/dispatchgate/README.md) отделяет новую SQL
  область от прежней Go/TLA+ модели К20. Go/TLA+ не расширялись и не считаются
  доказательством новых переходов.

## К23

Marker хранит roster_version из неизменяемой подготовки. Платформенная роль
под gate lock проверяет CAS roster/incarnation и пишет полный roster,
actor/basis/digest с повышенной версией. Основание тех же backend без
перезапуска — доверенное утверждение платформы; SQL не удостоверяет сеть.

`dg29_roster_first`: platform удерживает незакоммиченную смену, consume ждёт
её PID; после COMMIT получает PGA01. Unused затем оформлен Refused по
существующему основанию инвалидированного поколения. Gate остаётся Open,
hold сохраняется. Повтор refusal возвращает исторический proof.

`dg29_consume_first`: consume удерживает parent до COMMIT; смена ждёт,
затем повышает версию. UseAuthorized остаётся late, Refused запрещён.
Лёгкая смена маршрута не создаёт UNKNOWN новой инкарнации. Адрес нельзя
отдать другой регистрации до completion по RG-05.

Проверены CAS/replay/payload mismatch, actor/full-roster/digest, отказ marker
из старой подготовки и новая отдельная подготовка актуального маршрута.
Исторический marker replay не освежает версии и не даёт I/O.

## К22

UID/TLS/generation mismatch вызывает SuspendUntrusted текущего gate.
Сценарии закрывают gate после создания observation: старый detached reader
не теряет incident по устаревшему CAS. История/hold/use сохраняются,
qualification очищается, scope помечаются для recheck. Объявление поколения
не очищает уже существующий incident.

Платформа объявляет новую инкарнацию с CAS: gate закрыт, qualification=NULL,
cluster_generation/gate_version повышены, все scope bindings на перепроверку.
В той же транзакции Unused → Refused с полным use event/proof; потреблённый
сохраняет UseAuthorized и получает UNKNOWN-задание для классификации.
Immutable marker, прежние events и holds не переписываются.

RG-T14 проверен с двумя markers разных use state. Exact replay не дублирует
отказ/UNKNOWN. Обе очередности announce/consume подтверждены barriers.
Fault на вставке UNKNOWN поставлен **после** обработки первого Unused marker:
Refused, закрытие, поколение, квалификация, recheck и journal откатываются вместе.
Новая квалификация/recovery не реализованы, публичного открытия gate нет.
UNKNOWN не является completion, новым Attempt verdict или отзывом permit.

## Проверки и evidence

Итоговый [run3/run.json](DISPATCH-GATE-ROSTER-codex-2026-10-16-evidence/run3/run.json):
PostgreSQL **18.6 Debian**, закреплённый Docker digest исходного SQL-среза.
**38 baseline PASS, 20 мутантов построены и пойманы, 18 lock barriers.**
47.830 с wall/monotonic, сна хоста нет; timeout/setup failure не засчитывались
как kill. Исходники до/после совпадают; контейнер и volumes удалены, cleanup=true.

Дополнительно: одноразовость consume в двух сессиях и после reconnect,
запрет replay, роли/scope/holder, expiry и вытеснение claim, wall-clock lease
после ожидания, consume/close в обеих очередностях, неполный use journal,
post-call synchronous_commit=off с полным rollback. Прежние 21 сценарий и
10 мутантов SG-01/02 входят в итоговый набор и прошли.

[audit.py](DISPATCH-GATE-ROSTER-codex-2026-10-16-evidence/audit.py) сверяет hashes,
сохранённые варианты SQL, конкретные транзакции/журналы, barriers и cleanup
без нового PostgreSQL. [audit.json](DISPATCH-GATE-ROSTER-codex-2026-10-16-evidence/audit.json).
Run1 отклонён: добавление lease consume сделало старый mutant anchor
неоднозначным; cleanup успешен. Run2 прошёл 35/19; после усиления принят run3.

## Границы и следующий владелец

Это conformance kernel с **синтетическими подготовкой, квалификацией, route/TLS
и основаниями платформы**, без runtime wiring. Полный registry/canonical codec,
enrollment/Retired, interlock передачи адресов, verifier backend, реальные
Witness/authorization bindings и classifier/requalification отсутствуют.
scopes.needs_recheck представляет инвалидацию только этого kernel.
Manifest/certificate должны связывать roster_version по спецификации,
но их SQL/verifier нет. RG-T1…T12 этим прогоном не закрываются.

Полные Operation/Effect FSM, budgets, криптографические Guard/trust/clock
use-site проверки, Go adapter с ambiguous-COMMIT recovery, PEP/transport
не подключены. Fresh consume до caller COMMIT не даёт подтверждённого права
отправки. Физических Kubernetes I/O kernel не выполнял. Exactly-once HTTP,
HA/durability topology, host crash и потеря ответа именно COMMIT не заявляются.
B3 выключен.

Claude: read-only review спецификации ред. 5 и SQL diff поверх
[SG snapshot](DISPATCH-GATE-SQL-RECHECK-codex-2026-10-16-evidence/run/),
затем runner по README, ожидается 38/38 и 20/20. Особое внимание: DG-29,
immutable roster bindings, separate UNKNOWN/UseAuthorized, atomic fault после
Refused, platform/runtime права и отсутствие auto-resume. Коммит нового
SQL-среза — после независимого review по порядку владельца.
