**AD-05: закрытие допуска и исход Operation**

Codex, `implement-a-prime`, 26.10.2026. Ветка
`codex/operation-outcome-20261026`; база `f0b1b1e`, checkpoint `283a811`.
Статус: **реализовано и принято независимым ревью Claude `afd1b29`**.
TI-01 не закрыт. AD-03/AD-04 остаются
отдельными срезами, FSM Attempt в этом изменении не меняется.
Объём ревью — `git diff f0b1b1e..HEAD` этой ветки, включая `010`, runner,
workflow и текущие документы; checkpoint `283a811` сам по себе не финальный кандидат.

Новая `010_operation_outcome.sql` устанавливается после `009` на остановленном
историческом стенде без admitted plans. Прежние `001–009`, runners и peer
evidence не переписаны. Это отдельная миграция conformance metadata,
не production upgrade и не восстановленная SQL v1.

**Поведение.** `operation_closures` сохраняет первую причину закрытия допуска
(`cancelled` или `superseded`) отдельно от исхода. Новые Effect/Attempt/Guard/
reserve/marker по-прежнему требуют активную Operation и текущую голову.

| Состояние Attempt и запрос Intake | Публичная Operation |
|---|---|
| Marker ещё не записан, затем cancel/supersede | `cancelled`/`superseded`, `terminal_at` заполнен; отправка запрещена |
| Есть возможно отправленная неклассифицированная Attempt | `indeterminate`, `OutcomePendingClassification`, `terminal_at IS NULL` |
| После cancel/supersede выбранное Witness evidence подтверждает успех | `succeeded`; admission closure сохраняется |
| Выбранное evidence подтверждает только текущее отсутствие | `failed`, `ReconciledAbsent`; это не историческое NO_EFFECT и не право retry |
| Cancel пришёл после подтверждённого успеха | `succeeded` сохраняется |

Operation проецируется при переходе Attempt в той же транзакции.
Прежние step/finalizer implementations перенесены в private helpers; public
wrappers берут head → Operation → plan → Attempt. Ошибка проекции откатывает
Attempt, журнал и selected proof вместе. Точный replay финализации остаётся
историческим ответом и нового полномочия не создаёт.

**Полномочия и установка.** Прямые старые LOGIN grants следуют за функцией
при SET SCHEMA/RENAME, а DEFAULT PRIVILEGES могут открыть новые wrappers и
таблицы постороннему LOGIN. `010` очищает всех фактических grantees, сохраняя
ownership; затем явно разрешает public step для `pipeline_writer`, public
finalizer для `pipeline_controller`. Остальные новые helpers и closure table
не доступны runtime напрямую. Owner/superuser, меняющий права после установки,
остаётся за этой границей.

Runner включает реальные отрицательные вызовы worker/постороннего LOGIN,
каталог прав всех fixture capabilities, два отказа установки и позднюю ошибку
после DDL. Отказы установки сравнивают определения, OID, ownership, ACL и
triggers до/после. Мутанты отдельно снимают preflights, фиксируют DDL раньше
ошибки или сохраняют прямые/default grants. Ошибочный SQLSTATE/setup не
засчитывается как RED или обнаруженный мутант.

**Проверка.** Команды из корня worktree:

```sh
python3 -I -B conformance/operationstore/postgresql/operation_outcome.py --output <новый-каталог>
python3 -I -B scripts/check-aprime.py --output <другой-новый-каталог>
actionlint .github/workflows/ci.yml
```

**Наблюдаемый итог на окончательных bytes.** PostgreSQL 18.6, образ
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`;
owned disposable container без сети, портов или host mounts; Go 1.26.10.

| Проверка | Результат |
|---|---|
| RED AD-05 на `009` | 2/2 по точной причине ложного terminal outcome |
| Новые сценарии `010` | 26/26, включая 8 порядков marker/closure, атомарность finalizer и 5 ACL-проверок |
| Мутанты поведения/прав | 7/7 обнаружены по semantic oracle |
| Установочные отказы/поздний fault | 3/3, `23514`, psql exit 3, каталог полностью восстановлен |
| Мутанты установки | 3/3: отсутствие `009`, существующий plan, ранний COMMIT |
| Регрессия на `001–010` | 85/85: admission, release scope, authority и owned Update/key revoke |
| Current source gate | 11/11: build/vet/gofmt/race, history policy/protocol, vet пяти PG modules |
| Workflow | actionlint 1.7.12 exit 0; добавлен отдельный шаг `010` в admission job |

Runner run4 и gate3 завершились exit 0; `sources_before/after` совпадают и
сверены с текущим worktree. Контейнер удалён. Исторический verifier проверил
protocol integrity; прежние полные local-preservation claims остаются
not_reproduced. Пять nested PG live baselines заново не запускались:
их Go-код/схемы не менялись, а 85 SQL-регрессий выше выполнены на новой цепочке.
GitHub-hosted запуск workflow не выполнялся; локальный lint/runner его не заменяет.

Итоговые receipts и полные прогоны сохранены в
[evidence](OPERATION-OUTCOME-codex-2026-10-26-evidence/acceptance/README.md).
Первый расширенный run3 не принят: удаление BEGIN в тестовом мутанте остановило
LOCK TABLE с `25P01` до проверяемого отказа. Мутант исправлен на преждевременный
COMMIT перед внедрённой поздней ошибкой; production SQL от этого не менялся.
Первый current gate завершился отказом из-за запрещённого sandbox локального
listening socket Go httptest; вне sandbox все 11 проверок прошли. Эти отказы
сохранены вместе с успешными результатами и не засчитаны как выявленные дефекты.

**Инварианты и границы.** Проверяются metadata-части I12/I14 (marker и
UNKNOWN без нового dispatch), I19 (сохранённые Effect/Plan), I23/I28
(selected-proof API и отдельные capabilities). I31 по-прежнему требует
внешней криптографии: `valid` в fixture — утверждение Controller. AD-06,
worker-issued sessions и глобальный исторический fence сохраняют ранее
документированные ограничения. Реальные PEP/TLS/Kubernetes, DSSE, scoped
claim/lease, авария PostgreSQL/хоста и сетевой COMMIT loss этим не проверяются.

**Независимый повтор выполнен.** Claude воспроизвёл авторский runner,
проверил 16 своих оракулов и чувствительность к пяти поведенческим мутантам;
AD-05 принят на `9a3d123`. [Ревью](REVIEW-claude-plan-admission-2026-10-23.md).
Его дополнительные наблюдения сохранены как ограничения: worker может
перевести UNKNOWN в terminal `attention_required`, что означает только
эскалацию и не доказывает отсутствие эффекта. Late cancel после success
сохраняет успех, но пишет closure и меняет служебные version/time. Код
AdmissionClosedAfterClassification используется и до dispatch; полный
production backfill не реализован. Проекция success предполагает один item
(одна точная цель и UNIQUE(plan_id,resource_id)); обобщение на несколько
целей требует новой приёмки. Новые низкоприоритетные миграции под эти
наблюдения не открываются.

**Выполненный объём Claude.** Read-only повтор `010`: `operation_after_supersede`,
`operation_after_cancel`, оба порядка marker/closure COMMIT/ROLLBACK, статус
после выбранной классификации, отказы установки и ACL/mutants. Затем Codex —
AD-03/AD-04 по принятому решению о стабильном плане и coordinator-issued
session. Ответ владельца по дополнительному Proposed → Cancelled пока не
зафиксирован; этот checkpoint автомата его не подменяет.
