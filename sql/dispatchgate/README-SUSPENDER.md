# К24: отдельная роль для suspend

Срез Implementation поверх `001_gate.sql` и SR-02…05. Старые SQL/runner
сохранены; это additive conformance migration, не production operation-store
rollout. По поручению владельца проведён отдельный проход саморевью Implementation;
это не независимое review Claude. Общий коммит разрешён владельцем.

Оператор одноразового стенда применяет `roles.sql`, `roles_suspender.sql`
один раз на сервер, затем в каждой новой БД — `001_gate.sql` и
`002_suspender.sql`. Повтор миграции отказывает, runtime её не выполняет.
Существующие platform credentials больше не имеют EXECUTE suspend;
detector получает отдельный LOGIN, purpose suspender и exact запись
suspender_clusters. Остальные platform API сохраняются. Никакой runtime
enrollment или выдачи credentials этот SQL не реализует.

У aprime_gate_suspender только USAGE API schema и EXECUTE suspend_untrusted.
Private tables/helpers, DML/DDL, dispatch/consume/close/refuse/roster/generation
и platform/owner роли недоступны. SESSION_USER с неверным purpose, без mapping
или только другого кластера получает PGA03. Group membership не заменяет
enrollment. Platform и executor получают 42501 на suspend.
В kernel нет Abort/Resume/requalification; добавление такого API должно
сохранить запрет EXECUTE suspender и проходить отдельную приёмку.

Вход suspend остаётся `(store UUID/schema/canon, physical UUID, request_id,
observation jsonb)`. Observation-v1:

```json
{
  "schema_version": 1,
  "physical_cluster_id": "00000000-0000-4000-8000-000000000002",
  "endpoint": "https://cluster.example:6443",
  "expected": {
    "kube_system_uid": "expected-uid",
    "spki_sha256": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "incarnation": 1
  },
  "observed": {
    "kube_system_uid": "observed-uid",
    "spki_sha256": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "incarnation": 1,
    "error": null
  },
  "mismatch": "tls",
  "observed_at": "2026-10-16T00:00:00Z",
  "session_ref": "caller-session-reference"
}
```

Версия — JSON number 1. UID — непустая opaque строка; SPKI — lowercase
sha256 с 64 hex; incarnation — положительный bigint JSON number. Timestamp —
UTC дата/время профиля RFC3339 с точностью до 6 знаков, часами 00…23 и
минутами/секундами 00…59; leap-second форма в этом профиле не поддерживается
([RFC 3339 §5.6–5.7](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.6)).
В endpoint отвергаются
пробелы, credentials/query/fragment; это проверка формы, не URL/roster verifier.
Observed значения могут быть null только с непустым error; например, TLS
не позволил прочесть UID/incarnation. TLS error допускается и при одинаковом
SPKI (например, другой отказ handshake). Bare flag, отсутствие поля, неверный
тип, чужой physical UUID или полностью совпавший report без ошибки — PGA01
без partial effects. Дополнительные диагностические поля сохраняются, прав
не дают; gate_version_observed в тесте демонстрирует устаревший snapshot.

Нет CAS по gate version, roster version или текущей incarnation и нет age cutoff:
старое свидетельство не отбрасывается. Ожидаемые поля приходят из удостоверенного
caller snapshot, но registry/verifier здесь отсутствуют. SQL проверяет структуру
и mismatch, а не сетевую подлинность или freshness. DoS захваченным detector
принят К24. Удостоверение endpoint/TLS и локальный PEP-отказ остаются TARGET.

Store pin/profile и exclusive gate lock удерживаются до caller COMMIT.
Incident/history/active-ref/request-id, qualification/recheck, hold/use и
неотзываемые permits сохраняют правила SR-05/К22. Смена только gate version
и состояния приостановки не меняет admission/roster/incarnation.
Ошибка recheck откатывает весь переход. Новая роль не открывает gate.

LOGIN fixture имеет lock_timeout=2s. 55P03 не подтверждает закрытие; caller
обязан надёжно сохранить pending request_id/observation и повторить до
confirmed COMMIT/receipt. Exact replay не дублирует событие. Уже выданный
permit остаётся late; повтор suspend не даёт нового consume или HTTP retry.
Durable queue/adapter не реализованы. Commit profile guard остаётся защитой
от ошибки честного adapter; известный SET CONSTRAINTS обход не устранён.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --output <новый каталог>
```

Runner использует закреплённый PostgreSQL 18.6 Docker digest из прежнего
runner, без сети/портов/host mounts, с отдельными LOGIN и обязательной очисткой.
13 новых cases, 14 semantic mutants, 35 прежних совместимых сценариев после
новой миграции. Семь старых platform-detector cases заменены явно: mismatch,
typed observation, scope/purpose, commit profile, receipt и timeout проверяются
новой ролью. Старый runner 42/26 сохранён отдельно и проверяет исходный kernel.
Счётчики suite не складываются в доказательство полной регистрации или B3.

[Спецификация ред. 6](../../handoff/ARCHIVE.md#dispatch-gate-store-boundary-implementation-2026-10-15.md),
[отчёт с фактическим результатом](../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-suspender-2026-10-16.md).
