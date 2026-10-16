# К24: suspend-only SQL capability и типизированное наблюдение

Codex, 16.10.2026, `implement-a-prime`. База — `0e9b83d` + SR-02…05;
во время работы Claude принял/закоммитил контракт `b0f771e`, SR `a378206`
и TLA+ `555c056`. Их SQL/runner/model файлы не редактировались.
**TESTED: 13/13 новых сценариев, 14/14 semantic mutants, 35/35 совместимых
регрессионных сценариев. По поручению владельца проведён отдельный проход
саморевью Codex и разрешён общий локальный коммит. Независимое review Claude
для К24 не заявляется.**

## Результат

Добавлены [roles_suspender.sql](../sql/dispatchgate/roles_suspender.sql),
[002_suspender.sql](../sql/dispatchgate/002_suspender.sql), отдельные
[README](../sql/dispatchgate/README-SUSPENDER.md) и
[runner](../conformance/dispatchgate/postgresql/check_suspender.py).
[Gate/store](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md) ред. 6 описывает
К24/DG-31. Срез additive; прежняя миграция и её 42/26 runner сохранены.
После принятия SR Claude базовый README обновлён ссылкой на additive К24
и границей базового 001 относительно 002; старый SQL-код не менялся.

У authenticated LOGIN с purpose suspender и exact store/cluster mapping
ровно один API EXECUTE — suspend_untrusted. Group-only LOGIN, чужой cluster
и неверный purpose дают PGA03. Executor/platform/PUBLIC дают 42501 на suspend.
С новой роли нельзя вызвать marker/consume/close/refuse/roster/generation,
писать private tables, DDL или получить owner/platform через SET ROLE.
Нового пути открыть gate нет. Роли registrar/drainer внутри platform не
менялись этим срезом; runtime эти права не получает.

Observation-v1 структурно проверяет UUID цели, credential-free HTTPS endpoint,
ожидаемые/наблюдённые UID kube-system, lowercase SPKI digest и положительную
incarnation, UTC timestamp и session ref. Наблюдённые значения могут быть
null только с явной ошибкой, например при TLS failure. Проверены 46 malformed
JSON и SQL NULL: PGA01 без изменений. Bare flag старого API больше не подходит.
Это структурная валидация, не сетевое удостоверение и не clock freshness.

Старый snapshot после roster/close/generation всё равно приостанавливает
текущий gate (version 3 → 4); CAS по прежней версии отсутствует. После ожидания
parent lock читается свежая gate version. Квалификация снимается, scopes
идут на recheck, история/holds сохраняются. Suspend первым запрещает consume
и позволяет platform-drainer оформить Unused как Refused. Consume первым
сохраняет UseAuthorized/late permit; suspend его не отзывает и UNKNOWN новой
инкарнации не выдумывает. Receipt сохраняет active incident и отдельный ID
нового observation; replay исторический.

55P03 по LOGIN lock_timeout не сообщает о закрытом gate. Exact pending
request/payload в fixture явно повторяется после снятия блокировки;
подтверждённый replay не дублирует incident. Требование durable pending и
немедленного локального PEP-отказа закреплено в спецификации, их runtime нет.

## Свидетельства

На прежнем SQL живой [probe-legacy.py](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/probe-legacy.py)
показал принятие одного mismatch flag: RED до новой миграции,
[legacy-red-live/result.json](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/legacy-red-live/result.json).
До GREEN runner проверил 14 испорченных SQL-копий по named oracle; setup,
timeout или другая причина не засчитывались.
Мутант stale_gate_cas делает правило строже и пойман положительным сценарием
старого observation; остальные варианты ослабляют guard/права или искажают receipt.

Принят [run4/run.json](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/run4/run.json):
PostgreSQL 18.6 по закреплённому digest, **53.497 с**, 22 наблюдённых lock
barriers; wall/monotonic согласованы, сна нет, sources unchanged, cleanup=true.
35 совместимых прежних сценариев выполнены **после** новой миграции. Семь
старых platform-detector сценариев явно заменены проверками новой роли.

Run3 13/13/35 был принят до саморевью. В саморевью обнаружена нормализация
времени `24:00:00` и `00:00:60` вместо отказа. Ошибка воспроизведена,
исправлена строгими диапазонами времени, добавлены два отрицательных входа и
мутант снятия диапазонов. Тот же reproducer подтверждает RED → GREEN.
[Отчёт саморевью](SELF-REVIEW-codex-dispatch-gate-suspender-2026-10-16.md).

Run1 отклонён из-за оставленного тестового CHECK после fault injection;
run2 — из-за дефиса в имени regression, использованного прежней фикстурой
как unquoted SQL constraint identifier. Оба исправления относятся к runner,
SQL между run1…3 не менялся. Оба стенда очищены, отклонённые результаты
сохранены: [rejected-runs.json](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/rejected-runs.json).
Первая sandbox-попытка legacy probe не получила Docker socket и не является RED.

[audit.py](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/audit.py),
[audit.json](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/audit.json),
[freeze/hash manifest](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/reviewed.json).

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --output <новый каталог>
python3 -I -B handoff/DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/audit.py
```

## Границы и следующий владелец

Не реализованы registration/TLS verifier, credentials enrollment/revocation,
detector/PEP/transport, durable pending queue, qualification/recovery, полный
Operation store и B3. Старый deferred commit-profile guard остаётся защитой
от ошибки adapter, с известным SET CONSTRAINTS bypass. LOGIN timeout — USERSET
настройка честного caller, не граница против захваченного клиента. DoS runtime
suspender принят К24. SQL-код не доказывает подлинность observations.

Владелец явно разрешил саморевью и общий локальный коммит, пока Claude
недоступен. Саморевью покрывает migration/roles/runner/spec, 13/14/35,
NULL/error observation, SESSION_USER/scope, wait-refresh, private ACL,
counter exhaustion и temp/search_path shadowing. Это не независимая приёмка.
CR513-01 можно исправить после этого freeze: контракт/регистрация не изменялись
Codex. Push выполняет владелец; будущая независимая перепроверка Claude полезна.
TL-01 от review TLA+ принят как ограничение модели; при следующей правке модели
следует назвать в README поглощение incarnation/qualified guards отсутствием
повторного Open. Нынешний SQL-срез модель не меняет.
