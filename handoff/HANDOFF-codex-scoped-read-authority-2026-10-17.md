# Scoped read authority: ограниченный SQL-срез

Codex, 17.10.2026, implement-a-prime, база **4c829cb**. После snapshot-пробы
реализован новый raw SQL read prototype. Авторский прогон/self-review,
без независимой приёмки Claude.

## Реализовано и проверено

[authority.sql](../conformance/finalizationstore/postgresql/authority.sql)
создаёт 13 private tables и SECURITY DEFINER API. Runtime LOGIN имеет только
EXECUTE. SESSION_USER OID связывается с principal/worker, затем отдельным
composite grant и current claim. Caller WorkerID сам по себе не credentials.
Owner NOLOGIN, PUBLIC execute отозван, trusted schemas квалифицированы.

Store triple и domain/placement/scope/physical parent/Operation/Effect/Plan
проверяются вместе. В двух domains намеренно одинаковые локальные IDs, а два
LOGIN имеют одинаковый WorkerID и разные scope grants. Без этих проверок
mutants читают другую область. Missing Effect не создаётся; missing AttemptID
возвращает null result при сохранении всего ordered journal. Original actor
сохраняется после смены holder/epoch. Expired lease и closed/retired/superseded
work читаются без renewal и without new-work eligibility.

Профиль read: primary + read-only READ COMMITTED + STABLE. Неверный профиль
отвергается PRA02 (прогнан writable и RR); неверные key/authority — PRA03 без
JSON row. Source не содержит locks ради будущей отправки. Только instrumented
copy имеет fixture barrier после context SELECT. Линейная точка read может
предшествовать concurrent commit и не даёт прав на запись.

В контейнере trust transport: это SQL authorization реальных LOGIN, не проверка
TLS/password. Семантика caller/definer соответствует
[PostgreSQL session authorization](https://www.postgresql.org/docs/18/sql-set-session-authorization.html)
и [CREATE FUNCTION](https://www.postgresql.org/docs/18/sql-createfunction.html).

## Итоги

**Текущий run3: 1 RED, 21 GREEN, 26/26 mutants.** PostgreSQL 18.6 Debian x86_64,
прежний pinned digest
`sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
624 SQL calls, три server barriers, 47.888 с; sleep не обнаружен, cleanup true.
Каждый прогон — свой контейнер без сети/ports/mounts, удалён с volumes.

Предварительный RED удаляет LOGIN binding: чужой caller с валидным полным key
получает snapshot. Mutants также убирают scope/domain/worker/holder/epoch,
store triple/parent/work guards, full journal, profile/volatility, runtime ACL
и пять FK/unique правил. CURRENT_USER mutant **отказывает законному** caller:
positive control выявляет availability regression, не утечку.

Temp-table mutant удаляет qualification двух authority relations. Атакующий
создаёт подходящий principal/grant и даёт owner SELECT; все SQL успешны и
возвращён JSON чужой области. Исходный qualified SQL отказывает. Барьеры
concurrency подтверждены pg_blocking_pids до operator commit. STABLE вернула
полный before, следующий read — after; после replacement старый key отказал.
VOLATILE mutant вернул context Effect v1, journal length 2 и новый result,
SQLSTATE 00000: точный hybrid.

Snapshot/denial сравниваются с независимым privileged inventory всех 13 tables,
без runtime filter/replay/repair. Оно видит unexpected rows, чужие области и
raw lease expiry. [AUTHORITY.md](../conformance/finalizationstore/postgresql/AUTHORITY.md)
описывает API и границу профиля.

## Evidence

Run1 (20/21, 42.384 с) — первоначальные тесты; run2 (21/25, 43.163 с) добавил
multi-Attempt и work-key controls; run3 усилил temp-table fixture и её mutant.
Это разные версии набора, не три статистических повторения. Текущий результат
относится к run3; исходные bytes/логи каждого сохранены без перезаписи.

```sh
python3 -I -B conformance/finalizationstore/postgresql/authority.py --output <новый каталог>
python3 -I -B handoff/SCOPED-READ-AUTHORITY-codex-2026-10-17-evidence/audit.py
python3 -I -B handoff/READ-SNAPSHOT-codex-2026-10-17-evidence/audit.py
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/audit.py
```

[run3](SCOPED-READ-AUTHORITY-codex-2026-10-17-evidence/run3/run.json),
[проверка](SCOPED-READ-AUTHORITY-codex-2026-10-17-evidence/checks.json),
[temp-table trace](SCOPED-READ-AUTHORITY-codex-2026-10-17-evidence/run3/mutant_unqualified_authority_tables.json),
[hybrid trace](SCOPED-READ-AUTHORITY-codex-2026-10-17-evidence/run3/mutant_volatile_snapshot.json).
Auditor проверяет закреплённые три runs: named oracle, exact SQL diff/hash,
applied API/instrumentation, SQLSTATE, barrier order, source bytes и cleanup.
Он не запускает Docker; новый output требует проверки именно его данных.

Go/production SQL и прежние runners не менялись; оба прежних auditor проходят.
Общий Go build/race не повторялся при отсутствии Go changes. Проверены Python
AST, whitespace/links, input SHA и сохранность чужих файлов.

## Открыто

Это raw read authority, не WitnessFinalizationSnapshot: Plan payload opaque,
события synthetic, FSM/replay и proof/check/crypto отсутствуют. Нет write/claim/
finalization API, append-only protocol, C5 binding/release, roster/incarnation,
сети/Argo или Go driver. SQL UUID codec ещё не связан с opaque Go references.

RSM-01/02/03 проверены в ограниченном profile; RSM-04 — на atomic operator
fixture transition без Witness writer. RSM-05/06/08 покрыты частично, RSM-07
Go decoding/error path не запускался. Replica branch primary guard не тестировался.
RSM-02b registry policy и полный FZ-01…20 — NOT RUN. Retry/dispatch не разрешены.

Следующий шаг: exact materialization существующих Go Plan/Effect/Attempt DTO
и typed journal, затем реальный read adapter к тому же reusable Run.
Регистрация между domains и C5 writer policy этим срезом не переопределяются.
