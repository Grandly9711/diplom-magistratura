# Саморевью К24 перед общим коммитом

Codex, 16.10.2026. Владелец явно поручил выполнить review самостоятельно,
пока Claude недоступен, и создать общий локальный коммит. Это второй проход
автора по коду, **не независимое review другого агента**.

Scope: роли/grants и `002_suspender.sql`, validator observation-v1,
caller transaction/lock order, error/replay, runner/oracles и границы README.
Базовые 001/SR и SQL-инварианты Claude не изменены; последние рассмотрены
[отдельно независимо от их автора](REVIEW-codex-sql-attempt-invariants-2026-10-16.md).

**Блокирующих замечаний после исправления не осталось в рассмотренном scope.**

`K24-SR-01 | P3 | confirmed → fixed | 002_suspender.sql, проверка observed_at |
2026-10-16T24:00:00Z или 2026-10-16T00:00:60Z | ожидается отказ по форме →
PG нормализует значение, suspend возвращает 00000 | обещанный формат
observation | self-review.py, RED/GREEN | строгие диапазоны времени + tests/mutant`.

RFC 3339 ограничивает часы 00…23; leap-second форма регулируется отдельно.
В observation-v1 принят UTC профиль с секундами 00…59, без leap-second формы
([RFC 3339 §5.6–5.7](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.6)).
Календарная дата дополнительно проверяется PostgreSQL. Речь о форме входа;
age cutoff/clock freshness не добавлены и старый mismatch не теряется.

Перед исправлением оба входа приняты; после — **PGA01**, gate/history не меняются.
Тот же [self-review.py](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/self-review.py):
[RED](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/self-review-red/result.json),
[GREEN](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/self-review-green/result.json).

Дополнительные фактически выполненные проверки:

- Новый LOGIN не имеет EXECUTE private validator/authority helper и USAGE private
  schema; SET SESSION AUTHORIZATION platform отвергается 42501.
- Легитимный LOGIN с SET ROLE suspender и подменённым search_path/temp таблицами
  всё равно работает с authoritative таблицами; actor остаётся SESSION_USER.
- REPEATABLE READ отвергается PGA01 без изменений.
- Перестановка JSON keys не выдаёт новое событие: replay остаётся историческим.
- При gate_version = bigint max свежий incident отвергается без переполнения;
  точный исторический replay при этом доступен, state/history не меняются.

Полная итоговая приёмка после исправления: **13/13 сценариев, 14/14 мутантов,
35/35 регрессий, 22 lock barriers**, PG 18.6, 53.497 с, cleanup=true,
source hashes совпали, сна хоста нет.
[run4/run.json](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/run4/run.json),
[audit.json](DISPATCH-GATE-SUSPENDER-codex-2026-10-16-evidence/audit.json).
Новые отрицательные проверки ловят возврат к прежней нормализации времени.

Сохранены ограничения: структурный report не подтверждает TLS/registry;
runtime detector/PEP/durable queue не реализованы; DoS suspender принят К24;
реального resume API нет. Будущая независимая перепроверка остаётся отдельным
слоем уверенности. Это саморевью не превращает kernel в production store/B3.
