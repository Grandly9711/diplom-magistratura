# SQL: запись неопределённого исхода первой Attempt

Codex, 17.10.2026. По слову владельца готовый AttemptReader закоммичен:
**0da2c3f** `feat(aprime): load historical attempts through PostgreSQL`.
Перед коммитом проверены packet audit, все 1026 staged blobs по SHA-256 и
`git diff --cached --check`. Push не выполнялся.

Продолжение — новый самостоятельный срез `conformance/uncertainattempt/`,
**пока без коммита**. Core/прежние закреплённые пакеты, WIP Claude и qodana.yaml
не изменены. Ни независимое ревью, ни приёмка Claude не заявляются.

## Результат

Добавлены SQL entry point `write_api.record_dispatch_uncertainty`, приватный
classification checkpoint и deferred commit-profile trigger на UPDATE Attempt.
Caller передаёт 16 scalar key/CAS параметров; state/Input/aggregate не принимает.

Поддержан ровно один prefix первой Attempt: Begin v1 → GuardAllow v2 →
DispatchCommitted v3 (Attempt executing/v2). SQL сверяет всю эту историю и
projection, затем атомарно пишет Attempt indeterminate/v3, Effect v4 и journal
Advance с пустым Basis/Reservation. MayHaveBeenSent и предыдущий journal
сохраняются. Новая запись содержит настоящий SESSION_USER OID, worker/epoch и
время БД. Ни NO_EFFECT, ни право на retry из этого не выводятся.

Полномочия проверяются по отдельному точному write grant, реальному LOGIN/OID,
worker и полному store/scope/parent/Operation/Effect/Plan пути. Порядок locks:
gate → claim → Operation → Effect → Attempt. Claim/lease и три CAS обязательны.
После последнего DML повторяются context/authority/lease/CAS проверки.

По контракту §6.2/§7 и gate boundary запись классификации допускается после
cancel/supersession и при closed/suspended gate. Старый checkpoint, который
обслуживает создание новой Attempt и требует active Operation, оставлен прежним.
Новый API требует active registration; completed/rejected Operation и retired
registration — за пределами этого узкого профиля, с отказом.

Затронуты I12/I16/I17/I24 на уровне prototype metadata: сохранение возможной
отправки, store pin, live lease/claim/CAS и атомарный журнал. Полные C5/Guard/PEP
и криптографические инварианты этим не закрыты. Stored Guard/Command остаются
структурными ссылками, а исходный Executing prefix создан оператором стенда.

## Наблюдавшиеся проверки

Команды и exit codes сохранены в `UNCERTAIN-ATTEMPT-codex-2026-10-17-evidence`.

- **Run2**, `run.py --output …/run2`, exit 0: PG18.6 Debian, Go1.27.1,
  pinned image afc7e2d…; **38 GREEN, 14/14 controls**, отдельный ожидаемый RED
  без добавления journal. 55.510610484s, host_suspended=false, cleanup=true.
- 53 отдельные case DB, **106 function receipts** (body SHA/owner/definer/
  volatility/search_path/actual EXECUTE), **7 серверных lock barriers**.
- **13 Go Decode/Replay/query checks**, включая запрет same-Effect retry.
  Psql→file→Go; нового database/sql writer здесь нет.
- **1207 SQL calls** стенда, не 1207 успешных переходов. Все возвращённые
  SQLSTATE и raw inventories сохранены; compare включает 16 таблиц.
- `verify.py --output …/common`, exit 0: **15/15** build/vet/gofmt/race,
  driver module vet и десять прежних packet audits. Root: **19 tested packages**.
  Единственный test SKIP — старый optional Groovy; live SQL SKIP нет.

Проверены create/update, коллизии local IDs между store, closed/suspended,
cancelled/superseded, rollback, null/stale bindings, actual LOGIN без grant/чужого
scope, отсутствие EXECUTE/private DML/SET ROLE. Повреждённые journal и projection
не восстанавливаются догадками. Ошибка journal INSERT откатывает уже выполненные
изменения Attempt/Effect. Новый worker после claim записывает собственный actor,
сохраняя прежнюю историю; старый worker отвергнут.

Два writer выполняют один CAS в обеих очередностях commit/rollback; после чужого
commit второй получает отказ, после rollback может записать единственный переход.
Истечение lease во время parent wait и после DML отвергает запись. Grant revoke
и изменение Operation CAS во время parent wait также видны после ожидания.

14 ослаблений: journal, terminal state, dispatch, event, Attempt increment, actor,
history equality, Attempt/Operation/Effect CAS, write scope, final fence и
ошибочные active-only/open-only restrictions. Последние два — проверка
доступности правильной классификации. У других controls обнаружены принятый
недопустимый вызов или неверный footprint; не все такие транзакции коммитятся.
Setup/неожиданный SQLSTATE/timeout не признаются пойманным мутантом.

## Авторское ревью

Просмотрены все новые SQL functions, privilege grants, исходные helpers, callers,
Go aggregate/FSM/Replay, retention/cancellation contract, test transport и его
разделение SetupFailure/OracleFailure. SQL matching сверяет целые Input и точные
версии prefix; basis metadata не выдаётся за проверенные доказательства.
Публичного arbitrary-state/update API нет. Production claim/membership writers
предполагаются соблюдающими тот же parent lock; их реализация не добавлена.

**UA-01 | P3 | confirmed/fixed | run.py@run1, wait_change.** Lease observer
искал только local scope_id. В seeded foreign store тот же UUID дал вторую
строку: `expected one row: ['f', 'f']`. Run1 rejected (exit 1), 16.585130007s,
cleanup=true; до GREEN не дошёл, его 11 предварительных controls не являются
принятой приёмкой. Исправление — domain_id + scope_id; Run2 прошёл. SQL writer
между этими прогонами не менялся. Это дефект test observer, не подтверждённая
ошибка runtime authority.

Повторная проверка `require_scope` после locks и повтор всего checkpoint после
DML частично перекрываются. Отдельное снятие лишь одной промежуточной проверки
не выдаётся за доказуемо пойманный мутант; проверены снятие scoped checks целиком,
revocation interleaving и отдельное снятие final fence на истечении lease.

Commit-profile guard имеет ту же известную границу, что initial writer:
`SET CONSTRAINTS ALL IMMEDIATE` перед `synchronous_commit=off` обходит отложенный
контроль. Отдельный boundary case это воспроизводит. Без IMMEDIATE COMMIT даёт
PIA04 и полный rollback. Это защита от ошибки доверенного adapter, не sealed
transaction policy. Lease проверен после последнего DML, не отдельным COMMIT hook.

Новых подтверждённых runtime-дефектов при этом авторском ревью не найдено.
Это не независимая проверка и не заявление об отсутствии ошибок.

## Открыто и следующий шаг

Полный `AttemptStore`, generic Advance/retry, runtime Go adapter uncertainty,
запись Guard/Dispatch prefix, процессы, C5/holds, trust/signatures, Kubernetes и
Argo остаются TARGET. Новый API отклоняет вторую Attempt и любые другие prefix.
Полная unchanged AttemptStore conformance на PostgreSQL не запускалась.

DB/schema owner доверены, local trust не испытывает TLS/password. TCP COMMIT
loss, WAL/HA/restore не проверялись. Прототип не удостоверяет фактическую отправку,
историческое отсутствие эффекта или происхождение согласованно подменённых
operator records. Evidence auditor проверяет сохранённые bytes/results, не
перезапускает PostgreSQL и не заменяет reviewer.

Следующий безопасный срез — узкий database/sql adapter для этого entry point:
фиксированный transaction profile, отсутствие автоматического повторения,
неподтверждённый COMMIT и восстановление через готовый AttemptReader.

[Подробный контракт и команды](../conformance/uncertainattempt/README.md).
