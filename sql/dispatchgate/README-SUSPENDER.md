# Роль приостановки отправок

<details>
<summary>На других языках</summary>

**Русский** · [English](README-SUSPENDER.en.md) · [简体中文](README-SUSPENDER.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Миграция добавляет отдельную роль приостановки поверх базового gate. Она воздействует на состояние допуска в установленной области.

**Что проверить**

Разворачивайте миграции в зафиксированном порядке. Для проверки прав используйте LOGIN соответствующей роли в одноразовой БД.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [002_suspender.sql · aprime_gate.require_suspender](002_suspender.sql#L27)

Проверка или материалы · [roles.sql](roles.sql)

[Определения](../../docs/wiki/entities.ru.md#plan) · [Алгоритм](../../docs/wiki/workflows.ru.md#admission) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --help
```

<a id="record"></a>

<a id="к24-отдельная-роль-для-suspend"></a>

## К24: отдельная роль для suspend

Срез Implementation поверх `001_gate.sql` и SR-02…05. Старые SQL/runner сохранены; это additive conformance migration, не production operation-store rollout. По поручению владельца проведено авторское саморевью. Общий коммит разрешён владельцем.

Оператор одноразового стенда применяет `roles.sql`, `roles_suspender.sql` один раз на сервер, затем в каждой новой БД — `001_gate.sql` и `002_suspender.sql`. Повтор миграции отказывает, runtime её не выполняет. Существующие platform credentials больше не имеют EXECUTE suspend; detector получает отдельный LOGIN, purpose suspender и exact запись suspender_clusters. Остальные platform API сохраняются. Никакой runtime регистрация или выдачи credentials этот SQL не реализует.

У aprime_gate_suspender только USAGE API schema и EXECUTE suspend_untrusted. Private tables/helpers, DML/DDL, dispatch/consume/close/refuse/roster/generation и platform/owner роли недоступны. SESSION_USER с неверным purpose, без mapping или только другого кластера получает PGA03. Group membership не заменяет регистрация. Platform и executor получают 42501 на suspend. В kernel нет Abort/Resume/requalification; добавление такого API должно сохранить запрет EXECUTE suspender и проходить отдельную приёмку.

Вход suspend остаётся `(store UUID/schema/canon, physical UUID, request_id, observation jsonb)`. Наблюдение - v1:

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

Версия — JSON number 1. UID — непустая opaque строка; SPKI — lowercase sha256 с 64 hex; incarnation — положительный bigint JSON number. Timestamp — UTC дата/время профиля RFC3339 с точностью до 6 знаков, часами 00…23 и минутами/секундами 00…59; leap-second форма в этом профиле не поддерживается ([RFC 3339 §5.6–5.7](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.6)). В конечная точка отвергаются пробелы, credentials/query/fragment; это проверка формы, не URL/roster verifier. Observed значения могут быть null только с непустым error; например, TLS не позволил прочесть UID/incarnation. TLS error допускается и при одинаковом SPKI (например, другой отказ handshake). Bare flag, отсутствие поля, неверный тип, чужой physical UUID или полностью совпавший report без ошибки — PGA01 без partial effects. Дополнительные диагностические поля сохраняются, прав не дают; gate_version_observed в тесте демонстрирует устаревший снимок.

Нет CAS по gate version, roster version или текущей incarnation и нет age cutoff: старое свидетельство не отбрасывается. Ожидаемые поля приходят из удостоверенного caller снимок, но registry/verifier здесь отсутствуют. SQL проверяет структуру и mismatch, а не сетевую подлинность или freshness. DoS захваченным detector принят К24. Удостоверение endpoint/TLS и локальный PEP-отказ остаются TARGET.

Store pin/profile и exclusive gate lock удерживаются до caller COMMIT. Incident/history/active-ref/request-id, qualification/recheck, hold/use и неотзываемые permits сохраняют правила SR-05/К22. Смена только gate version и состояния приостановки не меняет admission/roster/incarnation. Ошибка recheck откатывает весь переход. Новая роль не открывает gate.

LOGIN тестовые данные имеет lock_timeout=2s. 55P03 не подтверждает закрытие; caller обязан надёжно сохранить pending request_id/observation и повторить до confirmed COMMIT/receipt. Exact replay не дублирует событие. Уже выданный permit остаётся late; повтор suspend не даёт нового consume или HTTP retry. Durable queue/adapter не реализованы. Commit profile guard остаётся защитой от ошибки честного adapter; известный SET CONSTRAINTS обход не устранён.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --output <новый каталог>
```

Runner использует закреплённый PostgreSQL 18.6 Docker дайджест из прежнего runner, без сети/портов/host mounts, с отдельными LOGIN и обязательной очисткой. 13 новых cases, 14 semantic mutants, 35 прежних совместимых сценариев после новой миграции. Семь старых platform-detector cases заменены явно: mismatch, typed observation, scope/purpose, commit profile, квитанция и тайм-аут проверяются новой ролью. Старый runner 42/26 сохранён отдельно и проверяет исходный kernel. Счётчики suite не складываются в доказательство полной регистрации или B3.

[Спецификация ред. 6](../../handoff/ARCHIVE.md#dispatch-gate-store-boundary-implementation-2026-10-15.md), [отчёт с фактическим результатом](../../handoff/ARCHIVE.md#handoff-implementation-dispatch-gate-suspender-2026-10-16.md).
