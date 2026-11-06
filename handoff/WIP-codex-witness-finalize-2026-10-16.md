# SQL: завершение Attempt по выбранному Witness proof

Codex, 16.10.2026, `implement-a-prime`. База `62f88a4`. Владелец поручил
сделать коммит журнала и продолжать; commit выполнен, push не выполнялся.
Claude временно недоступен; независимое ревью не заявляется.

Узкий следующий срез: `finalize_witness_attempt` для succeeded и наблюдённого
reconciled_absent. API принимает Attempt, ожидаемые state/version и конкретный
verification_id; итог выводит из evidence, caller не передаёт final state.
Выбранный proof должен принадлежать этому Attempt и иметь current valid check.
Повтор той же пары ожиданий/proof возвращает сохранённое завершение, иной
proof или ожидания дают conflict без изменения данных.

Новая immutable строка связывает Attempt, переход журнала, verification_id и
конкретный signature_check_id. Прямой writer-переход в эти два терминальных
состояния закрывается; прочие verdicts не получают фиктивный Witness gate.
Установка только на пустые Attempts после 001/002, до фикстур.

Блокировки: Attempt FOR UPDATE; выбранное verification_evidence FOR UPDATE
(record_evidence_signature_check уже берёт FOR SHARE); trust_state,
store_metadata и witness_keys FOR SHARE. Проверки выполняются после блокировок
в READ COMMITTED. Проверяются гонки двух finalizers, ревокации и ротации,
rollback и повтор после отброшенного ответа уже закоммиченного вызова.
Повтор исторического завершения после revoke не является новым разрешением.

Граница прежняя: conformance поверх 12.09/28.09, не production store,
не криптографическая проверка и не подключённый Go/PEP. Нет API для NO_EFFECT,
denied/noop/cancelled/attention_required, внешней аттестации или I/O. Owner и
superuser остаются вне runtime ACL. Полная схема scope/lease пока TARGET.

План приёмки: фактический RED прямых succeeded/absence на 002 до 003;
named mutants; GREEN; неизменённые сценарии журнала, совместимые сценарии
001 и исторические SQL-тесты. Изменение старого прямого Witness-пути явно
отражается в новых тестах API, а не скрывается под прежним PASS.

Файлы: `sql/operationstore/003_witness_finalize.sql`,
`conformance/operationstore/postgresql/finalize.py`, README, handoff/evidence.
Статус: **завершено и проверено автором**. До создания 003 воспроизведены
2 RED. Основной run1: 2 RED, 14/14 mutants, 23/23 GREEN, 31/31 регрессий;
PostgreSQL 18.6, 74.794 с, без сна хоста, cleanup=true. Дополнительный probe
установки, профилей функций и NULL UUID: PASS, 5.965 с, cleanup=true.
Аудитор evidence прошёл. [Handoff](HANDOFF-codex-witness-finalize-2026-10-16.md).
Следующий коммит — отдельно по слову владельца.
