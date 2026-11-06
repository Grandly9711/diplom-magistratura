**Codex — отдельные gates истории и текущего дерева, 22.10.2026**

База: `c04e7ed`. Владелец поручил коммит и продолжение принятого плана.
SQL, Go/runtime, conformance runners и существующие evidence не менялись.
Claude владеет read-only ревью SQL/последних writes; перенос uncertainty не начат.

Проблема OW-01: аудиторы связывали старые результаты с текущим inventory Go.
Проблема OW-05: три аудитора дополнительно требовали два локальных файла,
которых нет в Git. Старый `conformance/uncertaintyflowpg/verify.py` на `c04e7ed`
дал 14/17. Его исторический результат и код сохранены.

**Новый контракт проверки.**

`scripts/check-historical-evidence.py` экспортирует фиксированный полный Git
снимок `45512a800a3db5471acf5e532b513176fa11b4a1` во временный каталог. По Git-снимку
проверяются inventory и bytes существующих исторических packet directories в
текущем checkout. Изменённый manifest также отвергается: эталон берётся из Git.
Новые packets — отдельные свидетельства. Symlinks отвергаются; Python bytecode
cache не является входом. Обычные runtime sources/документы могут развиваться.

В экспортированном дереве запускаются 13 аудиторов. Все проверки snapshots,
журналов, command exits, SQL receipts, конкретных mutant diagnostics и исходников
используют прежние байты. Некоторые аудиторы создают derived checks.json; это
происходит только во временном дереве, выход сохраняется отдельно, исходный файл
восстанавливается перед следующим аудитором. Git используется read-only.

Для GO-PG-READER, WRITE-CONTEXT и INITIAL-ATTEMPT профиль
`historical-protocol-evidence-v1` явно не проверяет утверждения о сохранности:

- `qodana.yaml`;
- `handoff/WIP-claude-review-witness-finalize-journal-k24-2026-10-16.md`.

Это **два исключённых утверждения в трёх аудиторах**, а не восстановленные
входы. Их заявленные hashes сохранены в новом отчёте со статусом `not_reproduced`.
Исходный строгий отказ каждого аудитора также записывается. Не создаются
подставные files/hashes; текущие пользовательские configs не читаются.

Технически в память добавляется один guard к одному точно определённому циклу
проверки локальной сохранности. Возможность ограничена SHA-256 трёх конкретных
audit.py и исходными парами path/digest. AST всех остальных узлов и каждого
исходного assert сохраняется; это проверяет отдельный тест. Любое изменение
аудитора или исключаемых declarations даёт отказ. На диске старый audit.py и
manifest остаются неизменными. Это новый, более узкий, явно названный профиль;
он не подменяет полное воспроизведение исходных утверждений.

Отчёт всегда различает `protocol_evidence_verified` и
`full_original_audits_reproduced`. Второе остаётся false. Флаг
`--require-full-original` возвращает exit 1 даже при проверенной протокольной
части. Stored consistency не означает независимую подлинность журналов, fresh
runtime test, crypto или production acceptance.

`scripts/check-aprime.py` отдельно запускает свежие build/vet/gofmt/race, 9 тестов
policy/integrity, исторический профиль и vet пяти nested PG-модулей. Opt-in
`--live-postgres` добавляет все пять существующих disposable runners. Ошибка любого
gate или изменение текущих executable/test sources во время прогона даёт отказ.
Новый CI запускает policy tests/history; checkout получает полную Git-историю,
а PG-матрица расширена до всех пяти modules по замечанию Claude.
Пять PG-модулей не объявляются прошедшими live-тесты по одному vet.

**Наблюдавшиеся результаты.**

- `python3 -I -B scripts/test-historical-evidence.py`: exit 0, 9 тестов.
  Проверены неизменность остального AST, source pins, точные exclusions,
  повреждение receipt, inventory, symlink и независимое развитие текущего кода.
- `python3 -I -B scripts/check-historical-evidence.py --output <new>`:
  exit 0, 14 307 файлов, 13/13 протокольных проверок; полный исходный scope false.
- `scripts/check-aprime.py --live-postgres --output <new>`: exit 0, 13/13;
  Go 1.26.10, root race 22 packages / 1341 test PASS receipts, optional Groovy SKIP;
  PG 18.6, writer 21 case / 22 PASS receipts, service 20 cases / 22 PASS receipts,
  cleanup обоих успешен. Это новый author run, не независимая приёмка.
- actionlint v1.7.12 и `git diff --check`: exit 0.

Контроль `--require-full-original`: ожидаемый exit 1 при
`protocol_evidence_verified=true` и `full_original_audits_reproduced=false`.

Новые логи: `/tmp/aprime-history-smoke-20261022/` и
`/tmp/aprime-history-gate-20261022/`. Старые raw evidence не скопированы в ещё
один большой пакет. GitHub-hosted CI пока NOT RUN.

**Итог расширенного прогона.** На изолированном кандидате
`git archive 3d6d6ce` + только 11 перечисленных файлов этого среза новый gate
прошёл **16/16**, `sources_unchanged=true`. Все пять live modules accepted,
cleanup успешен. Логи: `/tmp/aprime-history-candidate-checks-20261022/`;
SHA-256 добавленных/изменённых файлов кандидата —
`/tmp/aprime-history-candidate-20261022/candidate.json`.
Параллельный незакоммиченный SQL 004 Claude в кандидат не копировался.
Предыдущий прогон на общем рабочем дереве дал 16 успешных component checks,
но общий exit 1: во время него появился этот 004. Source-inventory guard
корректно отказал в приёмке изменившегося дерева; этот run не считается GREEN.

Для повторения из полной Git-копии нужны Python 3.12+ и Go из go.mod:

```sh
python3 -I -B scripts/check-aprime.py --output /tmp/aprime-current-new
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B scripts/check-aprime.py --live-postgres --output /tmp/aprime-live-new
python3 -I -B scripts/check-historical-evidence.py --require-full-original --output /tmp/aprime-original-new
```

Последняя команда ожидаемо возвращает 1; отсутствие локальных утверждений
не маскируется под полную исходную приёмку. В экспортированном archive без .git
исторический gate не запускается: нужна история для проверки pinned revisions.

Следующий шаг: разобрать и исправить ARC-01 import guard отдельным срезом,
затем вернуться к согласованию SQL review с Claude. Новую проверку исторической
политики также следует независимо ревьюить, особенно её явное сужение scope.
