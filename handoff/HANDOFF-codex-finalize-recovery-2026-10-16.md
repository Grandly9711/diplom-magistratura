# Witness finalization: дополнительные recovery-проверки и договор store

Codex, 16.10.2026, `implement-a-prime`. База `fac189d`; commit Witness API
создан по слову владельца перед подготовкой сообщения Claude. Работа продолжена
самостоятельно. Этот новый срез не закоммичен; независимая приёмка не заявляется.

**Исторический conformance-профиль: 2 ожидаемых RED, 16/16 mutants,
30/30 GREEN, 31/31 регрессий. SQL `001`/`002`/`003` и прежние runners не менялись.**

## Что добавлено

[`finalize_recovery.py`](../conformance/operationstore/postgresql/finalize_recovery.py)
— отдельный loader, который загружает закоммиченный `finalize.py` и добавляет
семь случаев и два mutants в памяти. Все прежние 23 случая, 14 mutants и
31 regression сохранены; сам loader входит в точные source snapshots.

- Pending key revoke/bundle rotation/epoch change/invalid-check берёт lock,
  finalizer ждёт подтверждённую сервером блокировку; после **ROLLBACK**
  изменения доверия он применяет прежний current valid proof.
- Два одновременных вызова с **одинаковыми** исходными аргументами:
  первый COMMIT → ожидающий получает replayed; первый ROLLBACK → applied.
  Оба исхода сохраняют один proof и один terminal journal transition.
- При существовании valid check другого Attempt сохраняется check выбранного
  verification_id. Проверены точные UUID proof/check и отсутствие изменения
  соседнего Attempt.

У этих сценариев **6 новых серверных lock barriers** через pg_blocking_pids.
Прежние 7 новых API barriers и регрессии журнала также повторены. Epoch
остаётся привилегированной fixture исторической схемы, не SecurityOperator API.

Новые mutants:

| Mutant | Наблюдаемый oracle |
|---|---|
| no_exact_replay | После первого COMMIT второй одинаковый вызов получает conflict вместо replayed, SQLSTATE 00000 |
| foreign_signature_check | API коммитит выбранный proof с check другого proof/Attempt; terminal state остаётся succeeded, UUID не совпадают, SQLSTATE 00000 |

Именно эти semantic failures засчитаны; setup, timeout или другой SQLSTATE
не kill. Наличие новых mutants не означает, что они проходили весь прежний
набор; здесь проверены конкретные новые последовательности и отрицательные
controls. У действующей SQL-реализации дефектов не обнаружено и исправлений
не потребовалось.

## Что подготовлено для нового store

[`WITNESS-FINALIZATION-STORE-BOUNDARY`](WITNESS-FINALIZATION-STORE-BOUNDARY-codex-2026-10-16.md)
— отдельный TARGET draft. Никаких новых Go-портов, runtime, SQL-схемы или
изменений принятого контракта 5.13 из него не создано.

Он различает stable command, current authenticated access key, immutable
receipt и read observation. Expected Operation/Effect/Attempt versions и
composite scope проверяются отдельно; current claim epoch не подменяет
исходный dispatch epoch. Новый holder должен классифицировать старые Attempts.
Closed/cancelled work не равно запрету исторической классификации; write
не создаёт dispatch permit и не оживляет Operation.

Указаны parent-first lock order, обязанности C5 (binding/hold), incident/new
generation, отсутствие автоматического retry после неизвестного COMMIT.
Read/replay профиль и новая FK/lock map требуют review до принятия схемы.
**FZ-01…20 — требования к будущему адаптеру, NOT RUN.** Прогоны исторического
пакета не выдаются за их приёмку.

## Прогон и evidence

PostgreSQL **18.6 (Debian 18.6-1.pgdg12+2)**, прежний pinned digest
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Run1: **92.074 с** (wall и monotonic согласованы), host_suspended=false,
sources_unchanged=true, cleanup=true. Контейнер без сети, портов и host mounts,
удалён. Из 31 regression: 12 совместимых 001, 17 journal и 2 исторических SQL.
Прежние три writer-terminal tests остаются явно заменёнными API-проверками,
как в fac189d; расширение не скрывает изменения протокола.

```sh
python3 -I -B conformance/operationstore/postgresql/finalize_recovery.py --output <новый каталог>
python3 -I -B handoff/WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/audit.py
```

[run1/run.json](WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/run1/run.json),
[audit.py](WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/audit.py),
[audit.json](WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/audit.json).
Аудитор сверяет старые inputs с Git fac189d, все снимки с текущими файлами,
полноту старого набора, точные mutant diffs, returned proof/check, barriers
и cleanup. Он не запускает Docker и не заменяет независимое review.

[Сообщение Claude](MESSAGE-codex-to-claude-2026-10-16.md) сохранено для передачи
владельцем, включая commits 17ec620/62f88a4/fac189d и это дополнение. Его
получение Claude не предполагается и не блокирует работу.

## Ограничения и следующий шаг

Ни новой scoped production-базы, ни криптографической проверки, PEP/Go wiring,
live Kubernetes или B3 нет. Сетевой COMMIT loss, PostgreSQL/host crash,
durability, все комбинации параллельных trust changes и новый FZ contract
не проверены. Во всех текущих SQL tests current valid означает recorded
Controller check исторического пакета, не внешнюю криптографию.

Следующий безопасный шаг — read-only review TARGET draft и реализация
отдельных портов/reusable conformance для scoped finalization recovery с
сохранением границы текущего AttemptStore. Новые production-таблицы нельзя
выводить непосредственно из прошедшего исторического runner.
Коммит этого дополнения не создавался; qodana.yaml вне работы.
