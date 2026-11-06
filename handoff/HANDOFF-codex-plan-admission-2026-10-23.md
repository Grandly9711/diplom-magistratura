**TI-01 / PB-01…PB-07: реализация admission boundary**

Дата: 23.10.2026. Автор — Codex, `implement-a-prime`; база `5f8034a`.
Статус: **реализовано и проверено автором на исторической conformance-схеме;
ожидается независимое read-only ревью Claude**. TI-01 не объявлен закрытым.
[Контракт](PLAN-ADMISSION-STORE-BOUNDARY-codex-2026-10-22.md) уточнён по
[ревью PB](REVIEW-claude-plan-admission-boundary-2026-10-23.md). Коммит
read-only ревью `5f8034a` принят как нормальная передача, согласовывать каждый
такой коммит заранее не требуется.

**Что входит.** Новая миграция
[`007_plan_admission.sql`](../sql/operationstore/007_plan_admission.sql),
два новых runner, stdlib Go codec в `internal/adapters/postgresql/admissioncodec`,
job `admission` в CI, актуальные статус/контракт/README. Старые `001–006`,
старые runners, formal и evidence других срезов не изменены.

| Замечание | Реализация | Основные проверки |
|---|---|---|
| PB-01 | Locked current head потока и active deploy Operation при seal/Effect/Attempt/Guard/reserve/marker; supersede не запрещает классификацию отправленного | `inactive`, `stale_*`, `isolated_head`, `classification`, supersede против Effect/Guard/marker в обоих порядках, COMMIT/ROLLBACK |
| PB-02 | UNIQUE(plan_id, ordinal), стабильная пара вместо произвольного command key, одна Operation/plan и один plan/intent revision | `same_item_*`, `unique_item`, `second_plan`; executing/indeterminate/succeeded не дают второго Effect |
| PB-03 | Guard recorder своей purpose/scope, artifact authorization и policy из intent, observation от отдельной capability; use-site повторяет связи | `guard_*`, `stale_observation`, `observation_*`, `forged_capability`, raw grants; обычный Guard всегда через настоящий Guard LOGIN/API |
| PB-04 | Store вычисляет inventory/plan/action/precondition digests, header включает versioned context | 7 общих Go/SQL vectors, независимое вычисление header, `plan_hash`, мутанты revision и NULL/empty |
| PB-05 | Явный immutable container в item/admission Effect, точные template bytes из intent; owned binding/container/digest/UID/RV | `wrong_container`, `template_binding`, `owned_update`, key revoke COMMIT/ROLLBACK |
| PB-06 | Закрытый operator-owned SESSION_USER → purpose/scope registry, пять capabilities и два scope | `cross_scope`, `independent_scopes`, `raw_grants`, `default_privileges`, GUC/дополнительный EXECUTE не подменяют purpose |
| PB-07 | Observe item не даёт мутацию; deploy-only; session/run owner, scope, capability, epoch и lifetime | `observe_only`, `nondeploy`, `session_owner`, `session_expired`, `session_replay` |

**Сессии.** Рабочий вариант: platform регистрирует cluster identity и LOGIN/scope,
worker/observer создают ограниченную сессию своего запуска узким API. Cluster
и owner копируются из intent; caller не выбирает pin или чужой run owner.
Это предложенный технический вариант, вопрос владельцу отправлен; отсутствие
ответа не считается согласием. Session/config/context labels не удостоверяют
TLS. Независимая проверка pin/incarnation в Executor остаётся обязательной
TARGET-границей. Выделять registrar для каждой session в этом срезе не пришлось.

**Транзакции и права.** Новая работа блокирует head → Operation → plan →
Effect/Attempt. Owned binding на use-site использует evidence → trust → store
identity → Witness key → binding, согласованно с `003`; проверены ожидание
отзыва ключа и оба его исхода. Child append и seal блокируют одну private
строку плана и проверяют стадию после lock. Публикация head/session/plan/seal/
Effect/Guard и их новых audit events атомарна; fault injection откатывает
изменение. Registry/private helpers не доступны runtime. Raw DML в защищённые
core/audit таблицы отозван у стандартных runtime groups; тесты включают
DEFAULT PRIVILEGES. Runtime не получает владение, DDL либо обход триггеров.
SQL owner/оператор, который может отключить защиту, остаётся вне этой границы.

Установка требует `004/005/006` и отсутствия незавершённого исторического
dispatch; отказ происходит транзакционно без нового schema/API/ACL. Профиль
рассчитан на одноразовый остановленный стенд. Legacy plans не становятся
sealed, исторические строки не переписаны. Новые составные FK core Effects
добавлены NOT VALID для сохранения старых фикстур, но применяются ко всем
новым строкам. Отдельно проверены FK resource/Operation и испорченный draft
header как защита от будущей ошибки definer API.

**Воспроизведение.** Нужны Python 3, Docker и локальный закреплённый образ
PostgreSQL; runner не принимает endpoint рабочей БД. Каждый `--output` новый.

```sh
python3 -I -B handoff/REVIEW-claude-plan-admission-boundary-2026-10-23-evidence/probe.py . <baseline>
python3 -I -B conformance/operationstore/postgresql/admission.py --mutants --output <main>
python3 -I -B conformance/operationstore/postgresql/admission_extra.py --output <extra>
python3 -I -B conformance/operationstore/postgresql/effect_identity.py --output <old-profile>
python3 -I -B scripts/check-aprime.py --live-postgres --output <current-gate>
```

Авторские результаты на Go **1.26.10**, PostgreSQL **18.6**, образе
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`:

| Проверка | Результат | Evidence |
|---|---|---|
| PB baseline, профиль `001–006` | Семь недопустимых трасс и легальный контроль доходят до executing; чужая session и same-Effect retry отклонены | `pb-baseline/run.json` |
| Основной `007` | 52/52 GREEN, 20/20 mutants убиты точными named oracles | `verified-main/run.json` |
| Дополнительный `007` | 10/10 GREEN, 3/3 отказа установки (без 005, без 006, активный historical dispatch) | `verified-extra/run.json` |
| Сохранённый `006` | Установка 1, RED 6, mutants 5, GREEN 8, без 005 — 4, регрессия 77/77 | `historical-regression/run.json` |
| Current Go/PG gate | 16/16: build/vet/gofmt/race, history policy/protocol, vet и live всех пяти PG modules | `current-gate/checks.json` |
| Исторический protocol gate | 13 auditors, 14 307 файлов, pinned `45512a8`; полные original local-preservation claims не воспроизведены | `current-gate/history/report.json` |
| Workflow | actionlint 1.7.12 exit 0; новый admission job запускает оба runner | `actionlint.json` |
| Чистый Git-снимок кандидата | Те же 52 GREEN / 20 mutants и 10 GREEN / 3 отказа установки, оба exit 0, cleanup true | `clean-snapshot.json`, raw receipts в `clean-snapshot-runs.tar.gz` |

Все перечисленные CLI-прогоны завершились exit 0; ожидаемые SQL-ошибки установки
имеют SQLSTATE 23514 и psql exit 3. Все owned контейнеры удалены. Хэши исходников
до/после совпали; окончательные main/extra/current-gate проверены против
кандидата перед коммитом. Неудачная установка, timeout или другая причина
отказа не засчитываются в killed mutants.
Оба новых CI runner отдельно повторены на `git archive` дерева индекса
`515ba21d488c25f9c05d31e1a2dc61d05f25512b`, без `.git` и untracked файлов.
Исполняемые inputs совпадают с окончательным кандидатом; последующее добавление
receipts/документации не меняет проверенный код. Это локальный повтор job,
не запуск GitHub-hosted runner.

Положительный путь `007` доходит через настоящие SQL Witness submit/check и
controller finalize до `succeeded`; owned Update использует binding-фикстуру,
построенную после такого round trip. Это SQL metadata: fixture-подпись не
проверяется Go-криптографией. Регрессия 77/77 относится к сохранённой цепочке
`001–006`, а пять Go/PG modules — к своим прежним схемам, **не к адаптации
старых writers под `007`**. На `007` рабочие writes допускаются только новым API;
нового Go store adapter/composition root ещё нет.

**Открыто.** Независимая приёмка реализации TI-01; FW-03 (Witness expected
digest) и FW-04 (выбор/свежесть Witness proof); настоящий release authorization,
Witness signing/verifying и TLS pin/PEP; единая scoped lease/gate/hold/C5 база,
production migration и fault tolerance. Ужесточение Guard observation не
закрывает FW-04 для отдельного Witness evidence. Старая глобальная fence
используется только в историческом профиле. Scoped reads/confidentiality этим
срезом не доказаны. Store импортирует утверждения Intake/observer/Guard;
скомпрометированная capability не становится криптографическим источником
доверия. Seal и маркер БД не являются разрешением сети. Ограничение одного
Effect/item не решает межоперационное удержание цели для новых intents.

GitHub-hosted CI, kind/TLS, настоящий процесс и общий dispatch e2e — NOT RUN.
TLA+ не менялась и в этом срезе повторно не запускалась. Старые отдельные
доказательства dispatch не объявляются доказательством `007`.

**Пакет.** [PLAN-ADMISSION-codex-2026-10-23-evidence](PLAN-ADMISSION-codex-2026-10-23-evidence/README.md)
содержит окончательные raw receipts, hashes, source snapshots и архив
промежуточных авторских прогонов с сохранением исходных байтов. Ошибки setup
ранних прогонов отмечены в их run.json, не используются как RED.
Следующий шаг — read-only ревью Claude нового коммита на PB/TI трассах и
положительной вертикали; после его замечаний и исправлений — перенос uncertainty.
