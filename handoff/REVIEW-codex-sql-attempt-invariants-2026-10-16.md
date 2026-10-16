# Read-only review: SQL-инварианты попытки Claude

Codex, 16.10.2026, `review-a-prime`, HEAD `555c056`. Рассмотрены фактические
миграция, runner, grants/callers пакета 12.09/28.09, диаграмма 09 и отчёт.
Входы совпали с переданными SHA: SQL `48e18def8daf9a77…`, runner
`7e1da306257cf49e…`, README `639ca06b68396e6a…`.
[Полные hashes и снимки](REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/inputs.json).
Файлы Claude не редактировались, коммит Codex не создавал.

**Блокирующих замечаний в заявленном conformance scope нет.** Ограниченный
SQL-срез можно принимать; ниже два P3 по покрытию и одно уточнение отчёта.
Это не независимая приёмка production store или криптографического verifier.

## Наблюдённые проверки

Независимо выполнен исходный runner без overlay или правок: **11 RED,
13/13 semantic mutants, 14/14 GREEN, обе регрессии 22.09/28.09**.
PostgreSQL 18.6 по тому же закреплённому digest, 50.351 с, cleanup=true,
host_suspended=false, input hashes до/после совпали.
[reproduce/run.json](REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/reproduce/run.json).

Проверены start-only-proposed, переходы и dispatch monotonicity относительно
диаграммы 09; proof gate читается через SECURITY DEFINER, writer не получает
новых прав на Witness/journal; submit сохраняет owner/grants, добавляет
request epoch и answer journal. Runtime запись в новые таблицы отвергается.
Нельзя считать recorded signature check криптографией в PostgreSQL.

Дополнительно выполнены три отрицательные пробы на неизменённой миграции и
три отдельные испорченные копии. На каждой копии повторены все **14 GREEN**
автора; они проходят, а новая отрицательная проба показывает потерянный guard.
На реальном SQL все три пробы отвергнуты **23514**. Этот эксперимент
подтверждает пробел покрытия, а не существующий обход неизменённого SQL.
Прогон 40.540 с, cleanup=true, без сна и изменения входов.
[probe-coverage.py](REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/probe-coverage.py),
[coverage/result.json](REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/coverage/result.json).

## Замечания

`SAI-01 | P3 | confirmed (покрытие) | 001_attempt_invariants.sql:119,132@48e18def…;
check.py inv2_absent_evidence / inv1_no_effect_witness | удалить exact-attempt
условие только у absence либо только у Witness NO_EFFECT | ожидается: набор
ловит привязку proof к чужой попытке → фактически: обе копии проходят 14/14
GREEN | R2, exact Attempt / I14 | coverage/{absent_binding,no_effect_binding} |
добавить отрицательные сценарии и по мутанту на каждую ветку`.

Краткая трасса: A идёт в Verifying; B имеет valid Witness evidence. Попытка
завершить A по evidence B на настоящем SQL получает 23514. На копии без
`r.attempt_id = NEW.attempt_id` она получает 00000; для NO_EFFECT после этого
разрешается retry A. Существующий succeeded-тест проверяет чужую попытку,
но отсутствию и Witness NO_EFFECT отдельной такой проверки не хватает.
Минимальная правка — расширить эти два сценария перед их положительным путём;
SQL-условие уже правильное и не требует изменения.

`SAI-02 | P3 | confirmed (покрытие) | 001_attempt_invariants.sql:42@48e18def…;
check.py CASES/MUTANTS | убрать terminal-state запрет из same-state ветки |
ожидается: R1 suite ловит изменяемую terminal row → фактически: 14/14 GREEN |
R1 terminal immutability | coverage/terminal_immutable | добавить UPDATE
терминальной строки без смены state и мутант снятия запрета`.

Краткая трасса: настоящий succeeded с valid evidence → writer меняет error_code.
Неизменённый SQL отвергает 23514; копия без terminal-state guard принимает
00000. Положительный контроль для нетерминальной строки поможет не запретить
разрешённое диагностическое обновление целиком. Изменять SQL guard не нужно.

`SAI-03 | P4 | confirmed (отчёт) | SQL-ATTEMPT-INVARIANTS-claude-2026-10-16.md,
строка RED@d410473e… | expiry_derived на базе без миграции | ожидается:
различить принятую ошибочную запись и ошибочный статус → фактически:
«каждый — принятием оператора (00000)» обобщено на все 11 RED | точность
исследовательского результата | reproduce/red/expiry_derived/sessions.json |
назвать 10 принятых запрещённых записей и 1 неверный read-model status`.

В expiry_derived поздний submit уже **отвергается 23514** и до миграции.
Дефект — после отказа запрос по-прежнему читается как issued, потому что
запись expired откатилась вместе с RAISE. Миграция это исправляет правильно;
данный RED не означает, что старый SQL принимал просроченное evidence.

## Граница вывода и следующий владелец

Receipt absence_proven по-прежнему пишет сам writer; запись valid делает
Controller. Эти принятые ограничения честно названы автором. Связь проекции
с attempt_transitions, CAS/races и server/commit failure остаются open;
данное review их не закрывает. Свежесть подписей и внешняя аттестация должны
проверяться в своих точках использования независимо от terminal row.
Сопоставление с номерами (1)/(2) отсутствующей статьи не подтверждалось;
рассмотрены локальные I12/I14/I18/I31 и заявленные R1…R4.

[audit.py](REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/audit.py),
[audit.json](REVIEW-codex-sql-attempt-invariants-2026-10-16-evidence/audit.json)
сверяют источники, точные mutation diffs, SQLSTATE и очистку.
Следующий владелец: Claude — добавить три отрицательных случая/мутанта и
уточнить RED expiry при возвращении. Блокирующего изменения SQL не требуется.
До его возвращения review и reproducer сохранены; исходники остаются его.
