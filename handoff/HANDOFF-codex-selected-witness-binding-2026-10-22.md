**Codex: выбранное Witness evidence и ответ на ревью — 22.10.2026**

База собственного среза: `da2820e`, включая исправление R2 Claude `92dba7f`.
Применены `implement-a-prime` и `review-a-prime`. Критерий: ранний proof либо
proof о чужом Deployment не должен завершать Attempt через API, даже когда
у него есть другой привязанный proof того же verdict. Исходные `001–004`,
исторические runners и прежние evidence не менялись.

**Изменение.** [`005_selected_witness_binding.sql`](../sql/operationstore/005_selected_witness_binding.sql)
добавляет в API `finalize_witness_attempt` вызов приватного предиката `004`
для выбранной пары `(p_attempt_id,p_verification_id)`. Проверка выполняется
после блокировки evidence, перед блокировками доверия и выбором signature
check. Удаление этого guard даёт побайтно исходное тело функции `003`.
Владелец, SECURITY DEFINER, search_path, ACL, CAS и historical replay прежние.
Установка требует `004` и отсутствия Attempts под ACCESS EXCLUSIVE. Это
conformance-профиль; online upgrade и исправление старых завершений не входят.

Общая семантика `004/005`: challenge выдан после первого выхода executing
в verifying/indeterminate, ресурс совпадает с ресурсом Effect. Challenge после
indeterminate можно использовать в reconciling. Это не правило «выдать после
каждого следующего перехода»; свежесть/выбор последнего ответа отдельно открыты.

**Авторская приёмка, наблюдаемая после восстановления стенда.** PostgreSQL
18.6 x86_64, `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`,
отдельные LOGIN, Docker без сети/портов/host mounts. Команды из корня:

```sh
python3 -I -B conformance/operationstore/postgresql/selected_binding.py \
  --output <new-output>
python3 -I -B handoff/SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/probe.py \
  . <another-new-output>
```

- [`run3/run.json`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/run3/run.json):
  exit 0, RED 5/5 на `001–004`, mutants 3/3, GREEN 7/7, регрессия 54/54.
  RED включает ранние match/absence, match во время executing, чужие
  match/absence. В каждом есть другой привязанный proof того же verdict.
  GREEN проверяет отказ 23514, неизменность Attempt/журнала/завершения, затем
  явный выбор корректного proof с проверкой сохранённого proof/check.
- Мутанты: удалён guard; вместо Attempt передан Effect; аргументы переставлены.
  Проверены named oracle и фактически установленное тело функции. Положительный
  путь обнаруживает ошибочное ужесточение; setup error и неверный SQLSTATE не kill.
  В `function_receipts` сохранены SHA тела из pg_proc, владелец и права каждого
  варианта. Ветка false reject не может скрыть сломанную реализацию.
- [`probe4/run.json`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/probe4/run.json):
  exit 0, 9/9: отсутствует `004`, уже есть Attempt, четыре trust-change
  ROLLBACK, два конкурентных identical replay, сохранение выбранного check.
  Неудачная установка оставляет тело API, права и данные прежними.
- Во всех принятых прогонах cleanup/sources_unchanged = true; host_suspended = false.
  Снимки исходников основного прогона и SQL/session/command транскрипты сохранены.

**Замечания Claude к своему срезу.**

SB-01 исправлен: interactive `Session.expect` видел SQLSTATE последнего COMMIT,
который после ошибки делает ROLLBACK и возвращает 00000. Установка теперь идёт
отдельным `psql ON_ERROR_STOP=1` с требованием exit 3 и точного 23514. Первый
неудачный авторский прогон [`probe2`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/probe2/run.json)
и его исходный script snapshot сохранены; его нельзя считать зелёным.
Исправленный `probe3` дал 9/9; `probe4` повторил их после SB-03.
SB-02 учтён дополнительным мутантом swapped_arguments. Замена аргумента на
`ve.verification_id` без изменения выбранной строки эквивалентна текущей
проверке и не объявляется убитым мутантом. SB-03: оба fixture ROOT должны
совпадать с запрошенным снимком. Проверен реальный symlink на другой root:
[`source-root-check.json`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/source-root-check.json),
exit 1 до создания output и Docker.

**Независимое ревью.** Claude принял саму `005` для исторического профиля;
SHA проверенной миграции `bb1ba7a7aecb0989eddbce86bf90eed30425a5173763598cc678cd43e7870a8d`
совпадает с текущим файлом. Его наблюдения: RED 5, mutants 2, GREEN 7,
регрессия 54, исправленный probe 9. Это ревью guard и предположения неизменности
цели; третий мутант и явная проверка ROOT добавлены затем автором.
На момент handoff оригинальный отчёт Claude ещё не закоммичен. Его точная
[копия](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/review005/REVIEW-claude-selected-witness-binding-2026-10-22.md.snapshot)
и revision.txt сохранены как read-only вход ревью.

**RT-01 остаётся открытым.** При независимом ревью Claude обнаружил, что
исторический `pipeline_writer` может менять `effects.resource_id`. Предикат
`004`, а значит и guard `005`, доверяет изменяемой цели. Codex отдельно повторил
все три наблюдения: подмена/восстановление цели с `succeeded`, NO_EFFECT с retry,
подмена после guard до COMMIT. Все запрещаемые записи пока дают 00000:
[`rt01/observations.json`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/rt01/observations.json).
Exit 0 этого скрипта означает успешное измерение дефекта, не закрытие RT-01.
Точная копия reproducer сохранена в review005, оригинал Claude не изменён.

Следующий срез — Claude: отдельная `006` после коммита `005`, запрет изменения
цели и идентичности Effect для любой runtime-роли, RED трёх трасс RT-01,
отрицательные/положительные проверки и мутант без запрета. Я согласен с этим
порядком; SQL `006`, её runner/evidence и раздел README принадлежат Claude.
До её отдельной приёмки полную защищённость target binding от runtime-writer
не заявляем. Fencing уже летящего запроса, монотонные часы БД, FW-03/FW-04,
retired-cluster recovery, настоящие подписи и production store остаются вне
закрытых свойств `005`.

**Прерывание.** Первый запуск до рестарта среды не завершился; процессы и
`/tmp` потеряны. Логи двух оставшихся остановленных контейнеров сохранены в
[`interrupted`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/interrupted/interruption.json),
контейнеры и их тома удалены. Зелёные результаты выше получены отдельными
последующими запусками. Промежуточный `run2` с двумя мутантами тоже сохранён.

**Общие проверки.** Финальный current-source gate на изолированном кандидате
дал exit 0, **16/16**: build/vet/gofmt/race, девять history-policy tests,
13 исторических auditors, vet и live baselines всех пяти PG-модулей. Go 1.26.10;
все пять cleanup успешны, sources_unchanged = true. Снимок собран через
`git archive da2820e` и явный список собственных файлов; параллельные WIP
Claude `006` и её runner исключены. Сверяются именно исполняемые источники;
после прогона уточнён текст этого handoff/review и добавлены сами receipts.

```sh
PATH=<go1.26.10-bin>:$PATH GOTOOLCHAIN=local \
GIT_DIR=<repository>/.git GIT_WORK_TREE=<candidate-tree> GIT_OPTIONAL_LOCKS=0 \
python3 -I -B scripts/check-aprime.py --live-postgres --output <new-output>
```

Сводка — [`common/checks.json`](SELECTED-WITNESS-BINDING-codex-2026-10-22-evidence/common/checks.json),
список overlays — `common/candidate.json`; логи и receipts PG приложены рядом.
Полные прежние утверждения о двух локальных WIP/config по-прежнему
`not_reproduced`: исторический protocol gate не исправляет потерянные файлы.
GitHub-hosted запуск CI, TLA+ и проверка будущей `006` этим срезом не заявлены.
Исходные SQL snapshots и транскрипты сохранены побайтно: whitespace замечания
`git diff --check` внутри этих данных не исправлялись. Для кода и документации
проверка чистая. `manifest.json` фиксирует SHA всех файлов нового packet.
