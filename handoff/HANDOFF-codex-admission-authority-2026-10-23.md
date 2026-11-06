**AD-01/AD-02: разделение полномочий Authorizer и coordinator**

Дата: 23.10.2026. Codex, `implement-a-prime`. База — `a20c0c1`.
Статус: **реализовано и проверено автором в историческом metadata-профиле;
независимый повтор Claude ожидается**. Это не закрытие TI-01: AD-03…AD-05
остаются следующими обязательными исправлениями по решению владельца.
[Ревью и решения](REVIEW-claude-plan-admission-2026-10-23.md).

**Срез.** Новая `008_admission_authority.sql`, новый disposable runner
`conformance/operationstore/postgresql/admission_authority.py`, шаг job admission
в CI и текущая документация. `001–007`, старые Go/SQL runners, formal и peer
evidence не переписаны. Перенос uncertainty уже закоммичен как `fee30e1`
в изолированной ветке `codex/uncertainty-application-20261023`, в main не включён.

AD-01: raw INSERT/UPDATE/DELETE/TRUNCATE во все `pipeline_security` таблицы,
`evidence_objects`, новый registry проверок/roots и coordinator journal закрыты
для PUBLIC и стандартных runtime groups. Worker не может создать allow для
артефакта даже через уже существующий evidence object. Authorizer — отдельная
NOLOGIN группа, отдельный LOGIN и purpose/scope в закрытом registry, не Controller/
pipeline_writer. Дополнительный EXECUTE не подменяет purpose.

`record_release_authorization` записывает **результат внешней проверки** по
текущему operator-owned зеркалу bundle `release_authority`: scope, version/digest,
один разрешённый signer, active/current policy/trust, срок. Точные envelope/payload
bytes сохраняются; digest вычисляет store. Авторизация, signature metadata,
evidence и receipt проверки публикуются в одной транзакции. Stable ID replay
читает прежний результат и не продлевает срок; другой payload/actor/scope
отказывает. Первый профиль допускает только required_signatures=1, остальные
политики отклоняются. Тесты используют неподписанные metadata-байты и доверенную
Authorizer capability, **не настоящий Go DSSE verifier**.

Зеркало bundle в PostgreSQL само не является корнем доверия. Будущий Go
Authorizer обязан проверить точные DSSE bytes/PAE, Statement/predicate и их
связи с intent/target/spec/principal/request/transport по внешне закреплённому
bundle до записи результата. Независимый PEP перепроверяет их перед I/O.
Эти Go-процессы, строгий release codec и cryptographic tests ещё TARGET.
SQL не доказывает соответствие payload его объявленному artifact_digest.
Существующие operator-seeded authorizations исторической фикстуры сохранены;
подмену, закоммиченную до установки, `008` не обнаруживает.

AD-02: raw writes в `executor_epochs`, `executor_fence` и доступ к identity
sequence закрыты всем runtime groups, включая новые authority groups.
`manage_admission_epoch` доступна только coordinator-purpose: CAS advance/renew,
серверное время, ограниченный TTL, стабильный command ID и атомарный receipt.
Replay не продлевает lease. Fence/epoch блокируются в том же порядке при
проверке session, поэтому marker не проходит поверх конкурентной COMMIT смены
эпохи; проверены оба порядка и COMMIT/ROLLBACK. Это **исторический глобальный
fence**, coordinator — доверенная platform capability. Scoped lease не реализован;
глобальная смена platform-эпохи по-прежнему инвалидирует старые сессии всех scope.
Worker области A больше не может выполнить такую смену и затронуть B.

**Наблюдаемые результаты.** PostgreSQL 18.6 на закреплённом digest runners,
без сети/портов/внешней БД; Go 1.26.10 в текущем gate.

| Проверка | Результат |
|---|---|
| Независимый повтор probe Claude на `007` | Все измерения воспроизведены, exit 0, cleanup/source stability true |
| RED нового runner на `007` | 2/2: worker сам авторизует артефакт до executing; worker меняет fence |
| GREEN на `001–008` | 15/15: права, настоящий capability-путь, pin/trust/replay/scope, atomic failure, coordinator CAS, четыре race-порядка |
| Мутанты `008` | 4/4: возврат grant авторизации, возврат fence/sequence grants, пропущенный pin, пропущенные locks с опасным marker после смены epoch |
| Регрессия на `008` | 55/55: все 52 сценария `007`, owned Update и key revoke COMMIT/ROLLBACK |
| Установка без `007` | Отказ 23514, psql exit 3, новый API отсутствует |
| Current gate | 11/11, exit 0: build/vet/gofmt/race, history policy/protocol и vet всех пяти PG modules |
| Workflow | actionlint 1.7.12, exit 0 |

Основной runner exit 0, все owned контейнеры удалены, sources_before/after
совпали и сверены с кандидатом. Ошибка установки и неверный semantic oracle
промежуточных run1/run2 сохранены и не засчитаны как GREEN/RED или kills.
Полная исходная криптография не заявляется. Пять Go/PG live baselines для
переноса отдельно прошли до/после; текущий SQL-срез не меняет их схемы и не
перезапускает их как доказательство `008`. Здесь доказательство регрессии —
именно 55 SQL-сценариев на новой цепочке. TLA+/kind/DSSE e2e NOT RUN.

```sh
python3 -I -B conformance/operationstore/postgresql/admission_authority.py --output <новый каталог>
python3 -I -B scripts/check-aprime.py --output <другой новый каталог>
```

[Evidence](ADMISSION-AUTHORITY-codex-2026-10-23-evidence/README.md) содержит
raw receipts, commands, source snapshots, версии и архив промежуточных прогонов.
Проверка API GitHub Actions вернула 404; credential helper не дал доступного
credential. Результат первого hosted job admission **не наблюдался**. Запрошен
доступ/результат у владельца; локальный actionlint/runner не выдан за GitHub run.

**Дальше.** AD-03 — plan устойчивой цели без привязки к session, короткое
coordinator-issued полномочие worker/claim epoch на Attempt, проверка у маркера.
AD-05 — admission supersede/cancel отдельно от незакрытого исхода Operation.
AD-04 — typed denied/cancelled до dispatch и отсутствие тупика. Рабочий session
API из `007` пока не заменён: это явно открытая часть до следующего среза,
а не принятый production вариант. TI-01 закрывается только повторным ревью Claude.

**AD-06.** Окончательный отказ сервера до эффекта доверен Executor и может
открыть повтор того же Effect без Witness. Захваченный Executor способен
подделать receipt. Целевой повтор остаётся условной записью: owned Update по
UID/`resourceVersion`, Create только при отсутствии объекта. Реальный Kubernetes
adapter/PEP и неизменность цели должны обеспечить эти условия; данный SQL-стенд
их не исполняет. Completion proof B09 остаётся открытым: наблюдение Witness
«resourceVersion не изменился» само не исключает позднее применение запроса.
