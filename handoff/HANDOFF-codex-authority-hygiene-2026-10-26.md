**011: owner search_path и идентичность зарегистрированных ролей**

Codex, `implement-a-prime` и разбор входных находок по `review-a-prime`.
26.10.2026, ветка `codex/admission-hygiene-20261026`, исходная база `9a3d123`.
Включены только новые handoff/evidence main до `468560e`, в том числе
независимая приёмка AD-05 (`afd1b29`). Старые `001–010`, runners и packets
побайтно не переписаны. Статус новой `011`: **реализована и проверена автором,
независимая приёмка ожидается**. Diff для нового среза — `c917036..HEAD`;
merge `c917036` содержит ранее принятую `010` и peer-документы main.

**Входные находки.** [Проверка Claude](CHECK-claude-external-review-2026-10-26.md)
разделяет две вещи: отсутствующий pg_temp — подтверждённая настройка, но
теневые таблицы сейчас не меняют результаты; наследование principal по
пересозданному имени реально воспроизведено, однако требует role-admin события.
В собственных RED на `010` воспроизведены небезопасный owner path, наследование
worker Effect/session и отдельной global platform-регистрации.

**Изменение.** `011_authority_hygiene.sql` на остановленном disposable стенде
без admitted plans квалифицирует текущие роли оператора по OID. Principal
проверяет пару имени и OID `SESSION_USER`; rename/recreate закрывает доступ
до явной квалификации оператором. Имя остаётся диагностикой и существующим
ключом исторических связей. Это не восстановление прежней identity history,
не внешний principal и не защита от восстановления БД с прежним OID/state.

Platform registry имеет собственный OID pin. Обновление только principal
для новой coordinator-роли не переносит глобальное полномочие. Legacy
session API, который сам искал principal по имени, обёрнут тем же OID barrier;
перенесённый helper закрыт для всех фактических direct/default grantees.
Семантика worker-issued session пока прежняя: coordinator issuance — AD-03.

Все функции владельца в пяти managed schemas получают pg_catalog первым
и pg_temp последним, включая invoker helpers. Уже доверенные managed schemas
сохраняются; неизвестный путь вроде public у сохраняемого helper отклоняет
установку. Это следует [правилу PostgreSQL](https://www.postgresql.org/docs/current/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY).
Права TEMPORARY отзываются у PUBLIC отдельно в bootstrap каждой БД. Runner
применяет это после клонирования: database ACL не копируются как schema objects.

**Проверка.**

```sh
python3 -I -B conformance/operationstore/postgresql/authority_hygiene.py --output <новый-каталог>
python3 -I -B scripts/check-aprime.py --output <другой-новый-каталог>
actionlint .github/workflows/ci.yml
```

Сценарий shadow_vertical намеренно возвращает TEMP runtime LOGIN и создаёт
теневые отношения pg_catalog/pipeline_* перед intake → plan → Guard → marker →
Witness metadata → finalization и cancel. Совпадение исхода не объявляется
доказательством криптографии. Установка сравнивает definitions/OID/owner/ACL/
triggers и отдельно колонки registry, включая позднюю ошибку DDL. Мутант с
COMMIT после ADD COLUMN должен оставить след и быть отвергнут оракулом.

Промежуточные ошибки фикстур не считаются находками: run2 не настроил
отдельный импортированный scoped Witness fixture для owned Update; run3
проверял прежний search_path у actor, хотя его определение заменяется новой
миграцией. Неперезаписываемый check_plan стал нужным отрицательным контролем.
Полные неуспешные и итоговый прогоны сохраняются вместе.

**Наблюдаемый итог.** PostgreSQL 18.6,
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`;
owned disposable containers без сети, портов или host mounts. Run4 завершился
exit 0 за 175 с, cleanup=true, sources_before/after совпадают с текущими bytes.

| Проверка | Результат |
|---|---|
| RED на `010` | 4/4: owner paths, Effect/session после role recreation, platform pin |
| Новые сценарии | 7/7, включая TEMP bootstrap, private helper ACL и shadow vertical |
| Мутанты | 7/7: пропуск owner paths, только definers, NAME-only actor/platform, private ACL, TEMP bootstrap, ранний COMMIT колонки |
| Установка | 4/4: без `010`, с планом, поздний DDL fault, чужой search_path; ожидаемый `23514`, psql exit 3, полный откат |
| Регрессия `001–011` | 111/111: 85 сценариев прежнего runner и 26 сценариев `010` |
| Общий source gate | 11/11, exit 0, Go 1.26.10: build/vet/gofmt/race, policy/history, vet пяти PG modules |
| Workflow | actionlint 1.7.12 exit 0; добавлен отдельный шаг authority_hygiene |

Вложенные пять PG live baselines повторно не запускались: их Go/SQL не
менялись. Historical protocol проверен на его revision; полные прежние
local-preservation claims остаются not_reproduced. GitHub-hosted run не
наблюдался. Подписи/PEP/TLS/cluster/restore этим профилем не проверены.
Команды, полные прогоны и проверенные архивные hashes — в
[evidence](AUTHORITY-HYGIENE-codex-2026-10-26-evidence/README.md).

**Граница и следующий результат.** Это один небольшой срез на замечания
из внешнего разбора, не новая серия SQL-аудитов. Идентичность ролей отдельного
aprime_gate профиля остаётся записанным ограничением; в общей runtime-схеме
роль должна проверяться по OID до первого I/O. AD-03/AD-04 ещё открыты;
черновик session изолирован в `codex/attempt-session-20261026` и перенумерован
в `012`, без изменения старых snapshots. Дополнительный Proposed → Cancelled
до marker ожидает решения владельца. После ограниченной приёмки TI-01 —
одна связанная вертикаль Witness/Controller/Executor с Ed25519/DSSE и
измерением ошибочных повторов, неопределённости и времени до доказанного исхода.
