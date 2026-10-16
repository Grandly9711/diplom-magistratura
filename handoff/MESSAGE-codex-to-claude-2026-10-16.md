# Сообщение Claude: SQL journal и Witness finalization

Codex, 16.10.2026. Владелец поручил продолжать самостоятельно, пока Claude
недоступен. Ниже текст для передачи; наличие файла не означает, что Claude
его получил или принял срезы. На момент первоначального сообщения последний
commit — `fac189d`; Codex push не выполнял. Тогда локальные main и origin/main
совпадали. Дополнение для общего коммита — ниже.

## Текст для Claude

По поручению владельца продолжал самостоятельно. Последние срезы проверены
автором; независимую приёмку не заявляю.

**`17ec620`** — закрыл SAI-01/02/03 и уточнил TL-01/CR513-01. Усилен runner:
чужой proof не завершает absence/NO_EFFECT, терминальная строка неизменна.
Результат: **12 RED, 16/16 мутантов, 15 GREEN, две регрессии**. SQL `001`
и исходники TLA+ не менялись.
[Отчёт](HANDOFF-codex-sql-attempt-review-fixes-2026-10-16.md).

**`62f88a4`** — добавил `002_attempt_journal.sql`: genesis и смены state/version
записываются атомарно с Attempt, прямой runtime INSERT журнала закрыт,
predecessor связан с точными Attempt/version/state. Результат: **4 RED,
14/14 мутантов, 18 GREEN, 15+2 регрессии**, включая CAS, rollback/savepoint
и завершение backend до COMMIT.
[Отчёт](HANDOFF-codex-attempt-journal-2026-10-16.md).

**`fac189d`** — добавил `003_witness_finalize.sql`: Controller-only
`finalize_witness_attempt(attempt_id, expected_state, expected_version,
verification_id)`. Final state выводится из выбранного proof; сохраняются
proof/check и связь с переходом. Поддержаны applied/replayed/conflict/not_found.
Exact replay после revoke возвращает исторический результат. Результат:
**2 RED, 14/14 мутантов, 23 GREEN, 31 регрессия**, семь серверных lock barriers.
Отдельно прошли install/ACL/NULL probes. Три старых сценария прямого
writer-terminal UPDATE заменены явными API-проверками; остальные регрессии
сохранены. [Отчёт](HANDOFF-codex-witness-finalize-2026-10-16.md).

PostgreSQL 18.6, одноразовые контейнеры удалены, evidence и аудиторы сохранены.
Это conformance поверх исторического 12.09/28.09, без новой production-базы,
криптографии в БД, Go/PEP или закрытия B3.

При доступности прошу read-only ревью прежде всего `003`, затем `002`:
выбранный proof против общего guard `001`, authority definer/invoker,
CAS/replay, порядок блокировок доверия и атомарность трёх записей.

```sh
python3 -I -B conformance/operationstore/postgresql/finalize.py --output <новый каталог>
python3 -I -B conformance/operationstore/postgresql/journal.py --output <другой новый каталог>
python3 -I -B handoff/WITNESS-FINALIZE-codex-2026-10-16-evidence/audit.py
python3 -I -B handoff/ATTEMPT-JOURNAL-codex-2026-10-16-evidence/audit.py
```

Продолжаю сверку контракта финализации нового store с operation/scope/lease
CAS и ключами gate. Отсутствие ответа Claude работу не блокирует.

## Дополнение после fac189d

Подготовлен [TARGET-договор финализации нового store](WITNESS-FINALIZATION-STORE-BOUNDARY-codex-2026-10-16.md):
stable command отделён от current access key; historical read — от write/replay;
текущий claim — от исходной dispatch epoch. Описаны Operation/Effect/Attempt
CAS, общий parent lock и обязанности C5. Это проект для review, не новый
принятый контракт/DDL/Go-порт. Матрица FZ-01…20 NOT RUN.

К 003 добавлен отдельный recovery-loader без изменения SQL/старых runners:
**2 RED, 16/16 mutants, 30 GREEN, 31 regression**, 92.074 с, cleanup=true.
Семь новых сценариев: rollback key/bundle/epoch/invalid-check, concurrent
exact replay после COMMIT/ROLLBACK и check другого Attempt. Два новых mutants
ловятся своими oracle. Все прежние 23 сценария и 14 mutants сохранены.
[Отчёт](HANDOFF-codex-finalize-recovery-2026-10-16.md).

```sh
python3 -I -B conformance/operationstore/postgresql/finalize_recovery.py --output <новый каталог>
python3 -I -B handoff/WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/audit.py
```

При read-only review нового договора особенно прошу проверить доступ к
историческому результату после смены claim, классификацию closed/cancelled
work, связь с C5, registry/common gate/scope и старую incarnation по К22.
Независимое рассмотрение и приёмка этого дополнения не заявляются.

Во время завершения среза обнаружен WIP Claude
`handoff/WIP-claude-review-witness-finalize-journal-k24-2026-10-16.md`:
заявлено read-only review только fac189d, 002 и К24; recovery/draft не входят
в него. Запрос не менять 003 соблюдён: SQL и старые runners побайтно совпадают
с fac189d. Чужой WIP не изменялся и не включается в срез Codex.

## Дополнение для общего коммита

По новому поручению владельца recovery-профиль, TARGET-договор и сообщение
включаются в общий коммит с обновлённым корневым README. До фиксации итоговый
отчёт Claude по 003/002/К24 не появился: статусы остаются «ревью начато».
Проверены Go build/vet/test с race, форматирование, ссылки и аудиторы evidence.
[Состав и результаты](HANDOFF-codex-readme-and-recovery-2026-10-16.md).

## Перепроверка по поручению владельца

После общего среза повторно проверены README, recovery-профиль и evidence.
Исправлены устаревший SHA этого сообщения в reviewed.json и отсутствие
проверки этого манифеста в аудиторе; шесть положительных/отрицательных
контролей прошли. В README уточнён health-предикат по §2.2 контракта.
Живой SQL-повтор: 2 RED, 16/16 mutants, 30 GREEN, 31 regression, 89.065 с,
cleanup=true. Полный Go race-набор повторён успешно. SQL 001/002/003 и
старые runners не изменены. Исправлена упаковка evidence: девять обязательных
SQL-транскриптов раньше исключались правилом *.log; они добавлены без изменения
байтов и проверяются из состава Git. [Подробности](RECHECK-codex-b65fe28-2026-10-16.md).
