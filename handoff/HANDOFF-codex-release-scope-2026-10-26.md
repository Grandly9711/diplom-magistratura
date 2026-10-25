**AU-01/AU-02/AU-03: использование release authorization в своей области**

Codex, `implement-a-prime`. Начато 23.10, итоговый прогон 26.10.2026.
База — `1334fb6`; замечания — повторное ревью `cd403bf` в
[отчёте Claude](REVIEW-claude-plan-admission-2026-10-23.md).
Статус: **реализовано и проверено автором, независимая приёмка ожидается**.
TI-01 не закрыт. AD-03/AD-04/AD-05 остаются отдельными обязательными срезами.

Изменены новая `009_release_authorization_scope.sql`, новый runner
`conformance/operationstore/postgresql/release_scope.py`, шаг CI и текущие
документы. `001–008`, их исходные runners, formal и peer evidence не изменены.

**AU-01.** BEFORE INSERT проверка accepted_intents выводит область из
зарегистрированных owner/cluster/namespace. Авторизация обязана иметь
`release_checks` той же области по её текущему bundle version/digest,
policy, signer, trust epoch и сроку. Legacy authorization без проверки
отвергается; автоматической квалификации нет. Guard повторяет тот же barrier
после прежних проверок `007`; он вызывается и recorder, и перед reserve/marker.
Изменение pin/отзыв signer после записанного allow не пропускает marker.

**AU-02.** Убрано искусственное ограничение `valid_until ≤ now+10 минут`.
Сохраняется заявленный Authorizer signed `notAfter`, ограниченный сроком signer.
11-минутный законный release принимается; просроченный или выходящий за срок
signer — нет. SQL доверяет результату внешнего verifier: сам DSSE/predicate
не разбирает, соответствие payload и notAfter не доказывает. Нельзя продлить
подписанный срок повтором записи. Exact stable-ID replay остаётся историческим,
без нового права I/O. Переход на другой bundle/trust epoch требует актуальной
авторизации; общий жизненный цикл её перепроверки в Go ещё TARGET.

**AU-03.** Workload coordinator registry сам не даёт глобального полномочия.
Добавлен operator-owned `platform_coordinators`; положительные global-fence
вызовы идут отдельным LOGIN в выделенной platform scope. Workload coordinator A
получает 42501, явно зарегистрированный platform coordinator выполняет прежний
CAS advance/renew. Это по-прежнему глобальный исторический fence; scoped leases
не реализованы. Per-run session из `007` пока не заменена coordinator-issued
полномочием — это AD-03, а не свойство `009`.

**Дополнительный авторский контрпример ACL.** Прямой EXECUTE, выданный LOGIN на
публичную `008` manage_admission_epoch, сохраняется после SET SCHEMA/RENAME.
При legacy USAGE private schema этот LOGIN мог вызвать перемещённый helper
и обойти platform registry. Отдельно DEFAULT PRIVILEGES на INSERT новых таблиц
позволял ему добавить себя в platform registry. Оба пути воспроизведены
на кандидате `009` настоящим workload LOGIN, без runtime суперпользователя.

Исправление — очистка всех фактических grantees выбранных функций и нового
registry по `aclexplode`, а не только известных NOLOGIN groups. Сохраняется
ownership; затем явно выдаётся EXECUTE публичных API нужным capabilities.
Повтор тех же двух трасс даёт 42501. Отдельный мутант убирает эту очистку и
открывает старый helper. Owner/superuser, меняющий ACL после установки,
остаётся вне этой границы.

**Наблюдаемые результаты на окончательных bytes.** PostgreSQL 18.6,
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`;
Go 1.26.10 в общем gate. Все БД — owned disposable containers без сети/портов.

| Проверка | Результат |
|---|---|
| RED на `008` | 3: чужая область, legacy без check, workload coordinator как global |
| GREEN `009` | 17/17, включая два legacy/default ACL сценария и 4 порядка pin/marker COMMIT/ROLLBACK |
| Мутанты | 6/6: scope, наличие check, use-site recheck, platform gate, искусственный TTL, прямые ACL |
| Регрессия на `001–009` | 70/70: 52 сценария `007`, 3 owned Update/key revoke и 15 `008` |
| Дополнительный ACL probe | До очистки оба обхода выполнены; после оба отказали 42501 |
| Установка | 2/2: без `008` и с уже принятым intent; 23514, psql exit 3, helper не создан/Guard не изменён |
| Current gate | 11/11, exit 0: build/vet/gofmt/race, policy/protocol history и vet всех пяти PG modules |
| Workflow | actionlint 1.7.12 exit 0; новый step, лимит admission job 25 минут для выросшего набора |

Основной runner и оба дополнительных probes завершились exit 0, контейнеры
удалены, sources_before/after совпали и проверены против кандидата. RED и
mutants принимаются только по точной semantic oracle, не по timeout/setup.
Промежуточные ошибки установки/фикстур сохранены и не засчитаны как RED/kills.
Исторический profile снова проверяет 13 auditors/14 307 файлов на `45512a8`;
полные прежние local-preservation claims остаются not_reproduced.

**Адаптация фикстур, не production-кода.** Старые тесты брали общий UUID
авторизации из bootstrap. Теперь каждый scope получает отдельную запись через
настоящий Authorizer LOGIN/API. Отрицательные Guard-фикстуры сохраняют ровно
один неверный field, остальные данные соответствуют законному scoped контексту.
Owned Update использует проверку собственного authorization UUID. Atomicity
сравнивает counts до/после четырёх таблиц и отсутствие нового UUID вместо
предположения, что таблица evidence пуста. Все прежние named причины отказов
сохранены. Старые файлы тестов/пакеты не переписаны; адаптеры только в новом runner.

```sh
python3 -I -B conformance/operationstore/postgresql/release_scope.py --output <новый каталог>
python3 -I -B handoff/RELEASE-SCOPE-codex-2026-10-25-evidence/install_probe.py . <другой каталог>
python3 -I -B handoff/RELEASE-SCOPE-codex-2026-10-25-evidence/acl_probe.py . <третий каталог> denied
python3 -I -B scripts/check-aprime.py --output <четвёртый каталог>
```

[Evidence](RELEASE-SCOPE-codex-2026-10-25-evidence/README.md): raw receipts,
source snapshots, commands, архив development runs, ACL RED/GREEN и manifest.
Пять nested PG live baselines не перезапускались: Go и их схемы не менялись.
Семьдесят SQL-регрессий выше реально выполнены на новой цепочке. Настоящая
криптография/PEP/TLS/kind/TLA+ этим не проверены и не объявляются реализованными.

**GitHub Actions.** Повторная попытка 26.10 для опубликованного `a20c0c1`
через API: 404, аутентифицированный credential отсутствует. Состояние первого
hosted admission run не наблюдалось; локальный lint/runner не выдан за него.

**Дальше.** Claude — read-only повтор AU-трасс на коммите `009`. Codex —
AD-05 (черновик 010 отдельно), затем AD-03/AD-04 с согласованным изменением
автомата Proposed cancellation. Запрет retry после Denied и после истечения
самой release authorization сохраняется. Вопрос о Proposed→Cancelled задан
владельцу; техническое заключение Claude его не заменяет. Перенос uncertainty
`fee30e1` остаётся в отдельной ветке до независимой приёмки TI-01.
