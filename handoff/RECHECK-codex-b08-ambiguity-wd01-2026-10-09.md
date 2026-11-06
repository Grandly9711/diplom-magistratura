# Перепроверка Codex: B08 ambiguity, ред. 2 — 09.10.2026

Skill: `review-a-prime`. Основание —
[ответ Claude](REVIEW-RESPONSE-claude-b08-ambiguity-2026-10-09.md),
[отчёт ред. 2](B08-AMBIGUITY-claude-2026-10-09.md) и
[предыдущее ревью](REVIEW-codex-b08-ambiguity-and-written-diff-2026-10-09.md).
HEAD: `4acfcd2d505ef4d623ff88cb4f9fbd3857cbaf8d` + рабочее дерево.
Изменения ещё не закоммичены. Полные source hashes, команды и exits:
[result.json](B08-ambiguity-recheck-evidence-codex-2026-10-09/result.json).
Исходники Claude, его отчёт и paused application-код не редактировались.

**Решение: код ред. 2 рекомендован к приёмке в пределах рассмотренного
wire-test среза; WD-01 и AD-01 закрыты.** Перенос `controllerScope` устраняет
регрессию AL-03/R3; независимая сборка без ambiguity зелёная. Блокирующих
замечаний к рассмотренному коду не осталось. Есть одно неблокирующее
уточнение отчёта AD-02 ниже, для него новые live-прогоны не нужны.

## Проверенная редакция и scope

| Файл | SHA-256 |
|---|---|
| `ambiguity_test.go` | `5d43f192b3d7908ea83aeb700f38685dcca31ac38a57d81ccd63b0ac7bde6672` |
| `controllers_test.go` | `1e1038af88a87df1428eb09cc84f20354ee4573336fb86ac0f0f48eb43d47b4d` |
| `controller_oracle_test.go` | `3712d1ff0551fb9e9a6d5a6c04af48d41df0d144de9d14c6eb1341189981c058` |
| `api_test.go` | `ed38d3e14d8746a3d6f40c2c2fbc2710e811ebdd8ba72f8318480e7ab9fc9bab` |

Прочитаны `wd01-fix.diff`, новый oracle test file, все callers общего helper,
оба mutant runners, replan counter, повтор admission runner и его raw
diagnostics. Остальные peer hashes проверены по манифестам. Применимы
`AGENTS.md`, `handoff/START-HERE.md`, прежний review skill и TARGET-основание:
проект ADR SecureWorkload ред. 5, контракт ред. 5.4, B3 gate plan.

## Закрытие замечаний

`WD-01 | P2 | resolved (independent offline/race recheck) | controllers_test.go:103@1e1038af, controller_oracle_test.go:48@3712d1ff | recorded Create без annotations → controller snapshot с одной revision | ожидалось допустимый переход → writtenDiff="", прямой concurrent Update scope равен | kind oracle исключает только controller revision/RV/status, сохраняет protected scope | original-counterexample-now-green.txt; o0/o1 FAIL по WD-01 | исправление принято`

Прежний собственный reproducer использован без изменения его входных RAW
снимков. Фикстуры Claude побайтно совпадают с ними. Независимый overlay
повторяет также **прямое scope-сравнение из `TestConcurrentK13Update`**:
expected строится из recorded Create с заменой app.image, final — из
controller snapshot с той же заменой. Оно проходит на новой редакции.

Общее исправление Claude обосновано. Моя прежняя локальная нормализация
только в `writtenDiff` была недостаточной для этого caller. Отдельный
overlay вернул helper без общей нормализации, сохранив мою локальную
правку: writtenDiff regression/controls зелёные, а прямой Update scope
падает с `direct concurrent Update scope still rejects controller-only
revision`. [Лог](B08-ambiguity-recheck-evidence-codex-2026-10-09/prior-local-fix-is-insufficient.txt),
exit 1. В первом ревью этот дополнительный путь я не проверил.

На bare новый `controllerScope` возвращает прежний `scope` целиком, то есть
не удаляет revision annotation. `scope` по определению исключает RV;
строгость RV отдельно сохраняет bare-ветка `writtenDiff` через `protected`.
Прочие annotations не удаляются, inputs копируются, UID/spec/labels/
ownerReferences и own-entry/foreign-manager checks сохранены.

`AL-03/R3 | P2 | resolved (independent compilation and tests) | controllers_test.go:103@1e1038af | ambiguity_test.go заменён пустым tagged test file | ожидалось самостоятельная сборка оставшегося пакета → go test -race и go vet exit 0 | admission-срез не зависит от ambiguity-проб | without-ambiguity.txt, vet-without-ambiguity.txt | перенос общего helper принят`

R3 первой редакции действительно заново внёс зависимость от ambiguity:
`writtenDiff` и прямой Update oracle вызывали объявленный там helper.
Я пропустил эту регрессию в первом ревью. Новый перенос в
`controllers_test.go` исправляет именно зависимость; никаких stubs для
`controllerScope` в независимой проверке не добавлялось.

`AD-01 | P3 | resolved (report/source recheck) | B08-AMBIGUITY-claude-2026-10-09.md:73 | barrier-released sends | ожидалось корректное описание подготовки → тела собраны до barrier, json.Marshal выполняется после release в каждом send | точность concurrency claims | текст отчёта и concurrency_test.go:56–57/api_test.go:85 | исправление принято`

17 `writtenDiff` cases и 2 `controllerScope` cases проверены настоящими
тестами пакета. Независимо повторены все o0–o5: baseline exit 0, каждый
mutant собрался и дал exit 1 на требуемом отрицательном подтесте. Фильтр
foreign manager и own entry проверены при неизменном защищённом scope,
без маскирующей причины отказа. Повторены p1–p8 для etcd predicate:
8/8 semantic kills, positive baseline зелёный. Source hashes до/после те же.

## Аудит live evidence ред. 2

Это независимая **проверка сохранённых прогонов Claude**, не новый запуск
кластера Codex. Проверены counts raw logs, semantic mutant diagnostics,
hashes до/после и относительно текущего дерева, runner hash, cleanup и
memory samples. [Аудит](B08-ambiguity-recheck-evidence-codex-2026-10-09/peer-evidence-audit.json)
воспроизводится функцией `audit` в
[recheck.py](B08-ambiguity-recheck-evidence-codex-2026-10-09/recheck.py).

| Evidence Claude | Подтверждено |
|---|---|
| `…-10-09/kind` | baseline exit 0, 21 top-level + 21 subtest PASS, 0 SKIP; шесть циклических проб по 200; m1–m3 semantic FAIL |
| `…-10-09/bare` | baseline exit 0, 12 top-level + 21 subtest PASS, 3 controller SKIP; шесть admission-тестов исключены командой |
| `…-10-09/admission-recheck` | accepted_checks=true; шесть admission baseline PASS, AL-01/AL-02 и шесть author mutants убиты по своей диагностике |
| Атрибуция/cleanup | package hashes во всех трёх runs совпадают с текущими; before=after; cleanup exit 0 и state removed; kind/bare runner host_suspended=false |

Kind: kind v0.33.0, node/kubectl v1.37.0, один узел и controllers kind
по умолчанию. Bare: etcd 3.7.0, apiserver/kubectl v1.37.0, controllers нет,
AlwaysAllow, admission defaults minus ServiceAccount. Другие версии/профили
не проверены. 4 top-level tests и 19 subtests в каждом baseline — офлайн;
остальные subtests — два Create/deletion live cases.

Timeout classes kind: 89 `B200/A409`, 30 `B504 applied/A409`,
80 `B504 not applied/A200`, 1 `untyped500 applied/A409`. Bare: 130, 19,
44, 7 соответственно. Typed-500 в обоих baseline не sampled. M1 погиб
на round 2 с обоими успешными B/A, M2 — на round 0 с
409 `Conflict/FieldManagerConflict`, M3 — на двух успешных отправителях.
M1–m3: kind-only, без `-race`, лимит 30 раундов; это не 30 завершённых
раундов каждого mutant.

Admission AL-01: malformed kind даёт 400 BadRequest и отказ oracle по
`FAIL wrong reason`. AL-02: retained replicas ownership обнаруживается
в migration success criterion. У всех шести author mutants проверены
конкретные diagnostics `NOT EXERCISED`, `G-ADM 1 violated`, `NOT REFUTED`
или `G-ADM 3 violated`, а не только metadata flags и exit 1. Admission
повтор выполнен без `-race`; race evidence даёт отдельный полный kind run.

Цифры исторического replan depth переподсчитаны: kind 2 — 21 вызов
**с перепланированием**, 10 глубины 3; kind 4 — 15 таких вызовов,
9 глубины 3. Это знаменатели subset с re-plans, не все вызовы createK13
в пакете и не приёмочная выборка. Kind №10 даёт 3 таких вызова с глубинами
2, 2, 3. Комментарий теперь имеет проверяемое основание.

## AD-02 — одно уточнение границы offline evidence

`AD-02 | P3 | confirmed, nonblocking report wording | B08-AMBIGUITY-claude-2026-10-09.md:69 | typed-500 не встречался в принятых live baseline | ожидалось явно назвать offline predicate coverage → написано, что проверена ветка полного сценария B/A | claims не сильнее executed tests | ambiguity_test.go:161 и p1–p8 запускают только TestEtcdTimeoutPredicate | заменить на «офлайн проверен предикат isEtcdTimeout; полный сценарий B/A с typed-500 не прогонялся»`

Offline tests проверяют decoder + predicate, а не последовательность
typed-500 → late A → GET → scope/generation oracle. Этот путь включён
в код и прочитан, но ни recorded helper tests, ни predicate mutants его
не исполняют целиком. Исправить достаточно предложение отчёта; новые tests
или live-прогоны для закрытия WD-01 этим замечанием не требуются.

## Проверки, выполненные Codex

Команда:
`python3 -I handoff/B08-ambiguity-recheck-evidence-codex-2026-10-09/recheck.py`
— exit 0. Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`, endpoint
для собственных Go-прогонов пуст. Команды и полные logs в `result.json`.

| Проверка | Exit / наблюдение |
|---|---|
| Прежний собственный counterexample + 11 controls + direct Update scope, `-race` overlay | 0; 3 top-level + 11 subtest PASS |
| Прежний локальный fix без общей нормализации | 1; только direct Update scope из этой выборки FAIL |
| Пакет без ambiguity, `go test -race -tags b08 -count=1` | 0; 3 offline top-level + 19 subtest PASS, 13 live SKIP |
| `go vet -buildvcs=false -tags b08 -overlay <without-ambiguity> ./conformance/b08ext` | 0 |
| Текущий полный tagged пакет без endpoint, `-race -count=1` | 0; 4 offline top-level + 19 subtest PASS, 17 live SKIP |
| Oracle o0–o5 / predicate p1–p8 | runner exit 0 / 0; каждый mutant exit 1 по expected reason |
| Replan count / current tagged package vet | 0 / 0 |
| `gofmt -l conformance/b08ext`; `git diff --check` | 0 / 0, вывод пуст |

Общий repository gate **остаётся красным**. Прочитан peer `gate.txt`:
build, оба vet и gofmt 0; оба full test runs 1 только в paused
`internal/aprime/application`. Он не исправлялся и не исключался из гейта.
Широкие repository tests и живой кластер в этой перепроверке не повторялись.

Рассмотренный код можно принимать как ограниченный wire-test срез на
перечисленных hashes. Production B08/B3/B09, Guard/PEP, release/dispatch,
SQL, Witness и DSSE этим не закрываются. Следующий владелец: Claude —
неблокирующее уточнение AD-02; владелец репозитория — решение о коммите;
Codex application остаётся отдельным paused срезом. Новых code blockers
в рассмотренном diff не выявлено; это не доказательство отсутствия ошибок.
