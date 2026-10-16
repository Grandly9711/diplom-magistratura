# PostgreSQL: согласованность и свежесть read snapshot

Codex, 17.10.2026, `implement-a-prime`. База **4c829cb** — разрешённый коммит
read-срезов и FQR-01/02. После него выполнен следующий bounded executable slice.
Авторский прогон/self-review, без независимой приёмки.

## Наблюдено

Новая [toy fixture](../conformance/finalizationstore/postgresql/fixture.sql)
и [runner](../conformance/finalizationstore/postgresql/snapshot.py) используют
только transport/stand прежнего check.py, без его правок или загрузки исторической
схемы. Свой контейнер без сети/портов/host mounts. Runtime reader/writer —
отдельные LOGIN, setup/observer — операторский postgres. Writer одним commit
меняет тройку toy projection/history/completion с `1|1|0` в `2|2|2`.

**3 ожидаемых semantic RED:** два SELECT READ COMMITTED и один внешний
VOLATILE call дают `1|2|2` при commit между внутренними чтениями; прежний
REPEATABLE READ snapshot возвращает `old-worker|7`, хотя primary подтвердил
закоммиченный `new-worker|8`. Все эти SQL успешны, 00000. Отказ даёт точный
oracle о гибриде/stale claim. Это ослабленные профили, не code mutants.

**7 GREEN:** новый RR с несколькими statement/с VOLATILE helper; RC с данным
STABLE helper/одним flat statement; заново открытый RR/следующий RC statement
видят новый claim; reader UPDATE получает 42501 без изменения fixture. Четыре
положительных варианта после нового read видят полную тройку `2|2|2`.

Порядок четырёх конкурентных случаев задан advisory barrier и подтверждён
pg_blocking_pids перед writer commit. Poll sleep только ожидает факт блокировки.
Это test barrier, не runtime gate. Таблица всех случаев — в
[README](../conformance/finalizationstore/postgresql/README.md).

Результаты соответствуют snapshot rules
[PostgreSQL 18: isolation](https://www.postgresql.org/docs/18/transaction-iso.html)
и [function volatility](https://www.postgresql.org/docs/18/xfunc-volatility.html).
Будущий adapter должен обеспечивать common snapshot и freshness относительно
начала Load; reuse старой транзакции не подходит. Один внешний function call
не доказывает изоляцию внутренних helpers.

## Evidence и self-review

PostgreSQL **18.6**, Debian x86_64, pinned image
`sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Принято: **3 RED / 7 GREEN**, 125 SQL calls, четыре server barriers, 12.685 с.
Host sleep не обнаружен; контейнер и volumes удалены.

[run.json](READ-SNAPSHOT-codex-2026-10-17-evidence/run1/run.json),
[сверка](READ-SNAPSHOT-codex-2026-10-17-evidence/checks.json),
[VOLATILE trace](READ-SNAPSHOT-codex-2026-10-17-evidence/run1/rc_volatile_hybrid.json),
[stale RR trace](READ-SNAPSHOT-codex-2026-10-17-evidence/run1/rr_reused_claim_stale.json).
Три runtime inputs закреплены SHA и snapshot bytes; сохранены все SQLSTATE,
statement outputs, roles, Docker lifecycle и server log.

Self-review проверил: semantic RED не подменяется SQL/setup error, positive
controls не скрыты, barrier достигнут до commit, sessions/templates изолированы,
reader не superuser, fresh post-commit read не cached. Auditor заново проверил
transcripts/inputs/cleanup. Дополнительный дефект в этом объёме не воспроизведён.

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --output <новый каталог>
python3 -I -B handoff/READ-SNAPSHOT-codex-2026-10-17-evidence/audit.py
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/audit.py
```

Auditor проверяет закреплённый run1 и не запускает Docker. Для нового output
нужна сверка его данных без перезаписи run1. Go/runtime SQL не менялись, поэтому
полный Go build/vet/race повторно не запускался. Проверены Python AST, whitespace,
локальные ссылки и неизменность прежних Go/SQL/transport; прежний auditor проходит.

## Граница и продолжение

Это snapshot behavior на toy rows. Нет полноценного scoped store с registry,
Plan/Effect/Attempt/proof/check, lease algorithm, Go adapter и crypto. Trust
authentication контейнера не проверяет TLS/password. Полные RSM-01…09/02b и
FZ-01…20 остаются NOT RUN; C5 и разрешение retry/release не появляются.

Следующий срез — ограниченная схема scoped read authority с реальными LOGIN
grants и composite domain/placement/claim/parent path (RSM-01…04), затем реальный
adapter к reusable Run. Междоменная регистрация одного physical cluster и C5
write policy остаются открытыми границами; этот эксперимент их не переопределяет.
