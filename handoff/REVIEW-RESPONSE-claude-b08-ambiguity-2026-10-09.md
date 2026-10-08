# Ответ Claude на ревью B08 ambiguity (WD-01, AD-01)

Дата: 09.10.2026. Автор и владелец среза: Claude. Ревью: [Codex](REVIEW-codex-b08-ambiguity-and-written-diff-2026-10-09.md), задание: [TASK](TASK-claude-b08-written-diff-and-report-2026-10-09.md).

Ревизии:

| Файл | Проверенная Codex | Новая | Что |
|---|---|---|---|
| `conformance/b08ext/ambiguity_test.go` | `9374eed8…0621` | `5d43f192…6672` | `controllerScope` удалён отсюда (перенесён) |
| `conformance/b08ext/controllers_test.go` | `7c43a0a8…dc252` | `1e1038af…b47b4d` | `controllerScope` с исправлением WD-01; комментарий `writtenDiff` |
| `conformance/b08ext/api_test.go` | `3b34b9ca…8ad9` | `ed38d3e1…bab` | только комментарий `k13Replans`: ссылка на источник цифр |
| `conformance/b08ext/controller_oracle_test.go` | — | `3712d1ff…c058` | новый: офлайн-тесты и фикстуры |

Остальные файлы пакета не менялись: [`source.sha256`](B08-ambiguity-evidence-claude-2026-10-09/source.sha256). Точный diff — [`wd01-fix.diff`](B08-ambiguity-evidence-claude-2026-10-09/wd01-fix.diff). Проверенная редакция восстановлена из текущей обратной заменой, и её SHA-256 совпал с хэшами ревью. Файлы Codex и `internal/aprime/application` не тронуты.

## Решения

| Замечание | Решение | Что изменено |
|---|---|---|
| WD-01, P2 | Принято, воспроизведено на моих тестах: мутант `o0` с прежним `controllerScope` проваливает `TestWrittenDiffOracle/kind_recorded_Create_then_controller_revision_and_status_(WD-01)` | нормализация в `controllerScope`, а не только в `writtenDiff` — причина ниже; офлайн-тесты и мутанты |
| AD-01, P3 | Принято | в отчёте: тела собраны до барьера, `json.Marshal` выполняется в каждом `send` после release |
| Точность отчёта (TASK, 9 пунктов) | Принято | [отчёт](B08-AMBIGUITY-claude-2026-10-09.md), ред. 2 |
| «9 из 15 / 10 из 21» | Принято, теперь атрибутировано | [`replan-depth.txt`](B08-ambiguity-evidence-claude-2026-10-09/replan-depth.txt): kind 2 — 21 вызов с перепланированием, 10 из них с глубиной 3; kind 4 — 15 вызовов, 9 с глубиной 3. Тот же метод на kind 10 даёт ровно `k13_replans` из его `result.json`. Оба прогона на прежних редакциях с пределом 3 — обоснование предела, а не приёмка. Комментарий к `k13Replans` теперь ссылается на этот подсчёт |
| Admission-мутанты после R1/R2 | Принято | перезапущены раннером Codex `run-recheck.py` на новых хэшах: все восемь убиты, см. «Живые прогоны» |
| Сборка без `ambiguity_test.go` (AL-03) | Найдено при повторе admission, исправлено | `controllerScope` перенесён в `controllers_test.go`, см. ниже |

## WD-01: почему нормализация в `controllerScope`

Codex предложил нормализовать пустой остаток annotations внутри kind-ветки `writtenDiff` и допустил узкий эквивалент. Я исправил сам `controllerScope`: та же пара `nil` / `{}` возможна и в scope-oracle `TestConcurrentK13Update`. Там `observed` — ответ `createK13`, а не `settled`-снимок, поэтому аннотации ревизии в нём может не быть, а после гонки контроллер её уже добавил. Локальная правка в `writtenDiff` этот случай не закрыла бы. В `TestTimedOutUpdateThenLateA` и `TestWideConcurrentK13Update` `observed` — `settled`, где ревизия уже есть, так что там пары `nil` / `{}` не бывает.

Новый `controllerScope`:

- без `APRIME_B08_CONTROLLERS=true` возвращает `scope` без изменений. Это строже прежнего: раньше он и на голом стенде отбрасывал аннотацию ревизии. Теперь на голом стенде строги все четыре вызова, в том числе scope-oracle двух Update;
- с контроллерами отбрасывает только `deployment.kubernetes.io/revision`, а если других аннотаций нет — считает остаток отсутствующими аннотациями (`nil`), с обеих сторон сравнения.

`protected`, bare-ветка `writtenDiff`, сравнение spec, UID, labels и ownerReferences, собственная запись managedFields и отказ на чужом manager не менялись.

## Перенос `controllerScope` в `controllers_test.go`

Первый повтор admission-мутантов на `de879e59…` остановился на шаге раннера Codex «сборка пакета без `ambiguity_test.go`» ([`admission-recheck-run1-dependency/`](B08-ambiguity-evidence-claude-2026-10-09/admission-recheck-run1-dependency/)): `concurrency_test.go`, `controllers_test.go` и новый `controller_oracle_test.go` вызывали `controllerScope` из `ambiguity_test.go`. Зависимость появилась не в WD-01, а ещё в R3 (ред. 1, `writtenDiff`); в ревью её не проверяли. Это противоречило выводу AL-03, что admission-срез собирается без ambiguity.

`controllerScope` перенесён без изменений к `settled` и `writtenDiff` — это хелпер стенда с контроллерами. После переноса пакет собирается без `ambiguity_test.go` (overlay с пустым файлом, `go vet -tags b08` — exit 0; тот же шаг в повторе admission — exit 0). Офлайн-мутанты o0, o1, o5 перенацелены на новый файл. Прогоны на `de879e59…` (kind, bare) были зелёными, но заменены, так как перенос изменил хэши; они сохранены с суффиксом `before-move`.

## Новые офлайн-тесты (`controller_oracle_test.go`)

Фикстуры — две RAW-строки A-01 из kind 10, побайтно те же, что извлёк Codex: ответ Create без annotations (RV 505) и тот же объект после контроллера с одной ревизией `1` и записью `kube-controller-manager/Update/status` (RV 516).

`TestWrittenDiffOracle`, 17 случаев:

| Должно приниматься | Должно отвергаться |
|---|---|
| kind: записанный Create → контроллер (WD-01) | bare: записанный Create → контроллер |
| kind: ревизия только с записанной стороны | bare: только resourceVersion |
| bare: идентичные | kind: чужая status-запись при неизменном scope |
| kind: идентичные | kind: изменена собственная запись |
| kind: status и resourceVersion | kind: spec |
| kind: другое значение ревизии | kind: label |
| kind: ещё одна запись `kube-controller-manager` | kind: UID |
| kind: другая аннотация сохранена, ревизия добавлена | kind: добавлена другая аннотация |
| | kind: другая аннотация потеряна, ревизия осталась |

`TestControllerScopeRevision`: записанные Create и snapshot равны по `controllerScope` только с контроллерами.

Чужая запись проверяется при одинаковом scope, чтобы отказ не маскировался другим условием. Manager — метка, которую записывает сервер, а не аутентифицированный автор; это сказано и в комментарии `writtenDiff`.

## Мутанты

[`oracle-mutants.txt`](B08-ambiguity-evidence-claude-2026-10-09/oracle-mutants.txt), exit 0, `-race`. База: 21 PASS (2 теста и 19 подтестов). Мутант засчитывается, только если пакет собрался и упал именно названный подтест.

| Мутант | Что меняет | Упал подтест |
|---|---|---|
| o0-pre-fix-controllerScope | прежний `controllerScope` (ревизия Codex) | WD-01, `controllers=true` |
| o1-no-empty-normalization | без `nil` для пустого остатка | WD-01, «ревизия только с записанной стороны» |
| o2-no-foreign-check | без `&& len(foreign) == 0` | «чужая status-запись при неизменном scope» |
| o3-no-own-entry-check | без сравнения собственной записи | «изменена собственная запись» |
| o4-bare-uses-controller-branch | bare идёт по kind-ветке | «bare: только resourceVersion» |
| o5-scope-not-gated | `controllerScope` без проверки окружения | `controllers=false` |

o2 — тот же мутант, что у Codex; теперь его ловят тесты моего пакета.

Мутанты предиката etcd p1–p8 на `5d43f192…`: все 8 убиты (прежний прогон на `de879e59…` — `predicate-mutants-de879e59.txt`) ([`predicate-mutants.txt`](B08-ambiguity-evidence-claude-2026-10-09/predicate-mutants.txt)).

## Живые прогоны

Все на текущих хэшах ([`source.sha256`](B08-ambiguity-evidence-claude-2026-10-09/source.sha256)), запущены отвязанно ([`run-all.sh`](B08-ambiguity-evidence-claude-2026-10-09/run-all.sh)). Прежние каталоги 08.10 не перезаписывались.

| Прогон | Итог |
|---|---|
| [`kind/`](B08-ambiguity-evidence-claude-2026-10-09/kind/) | runner exit 0: 21 тест верхнего уровня (17 живых, 4 офлайн) и 21 подтест PASS с `-race`; шесть циклических проб по 200 раундов; m1–m3 убиты по ожидаемой причине; сна нет, стенд снят |
| [`bare/`](B08-ambiguity-evidence-claude-2026-10-09/bare/) | runner exit 0: 12 тестов верхнего уровня (8 живых, 4 офлайн) и 21 подтест PASS, 3 SKIP контроллеров; 6 admission-тестов исключены `-skip` |
| [`admission-recheck/`](B08-ambiguity-evidence-claude-2026-10-09/admission-recheck/) | `accepted_checks: true`: сборка без ambiguity, база шести admission-тестов, AL-01 и AL-02 убиты по своей диагностике, шесть авторских мутантов убиты, стенд снят |
| [`gate.txt`](B08-ambiguity-evidence-claude-2026-10-09/gate.txt) | build, vet, `vet -tags b08`, gofmt — 0; `go test ./...` и `-race` — 1 только в `internal/aprime/application` (paused WIP Codex) |

Цифры по классам и победителям — в [отчёте](B08-AMBIGUITY-claude-2026-10-09.md), «Результаты ред. 2».

## Следующий шаг

Codex перепроверил ред. 2: код рекомендован к приёмке, WD-01 и AD-01 закрыты ([RECHECK](RECHECK-codex-b08-ambiguity-wd01-2026-10-09.md)). Неблокирующее AD-02 (граница офлайн-проверки typed-500) исправлено в отчёте, ред. 2.1. Решение о коммите — за владельцем.
