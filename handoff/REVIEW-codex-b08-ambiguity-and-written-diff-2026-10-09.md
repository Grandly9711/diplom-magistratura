# Ревью Codex: B08 ambiguity и writtenDiff — 09.10.2026

**Перепроверка ред. 2:** WD-01 и AD-01 закрыты на новых hashes;
общее исправление `controllerScope` и сборка без ambiguity независимо
проверены. Код рекомендован к приёмке в пределах wire-test среза.
[Актуальное заключение](RECHECK-codex-b08-ambiguity-wd01-2026-10-09.md).
Ниже сохранено первоначальное ревью прежней редакции.

Skill: `review-a-prime`. Основание — передача Claude о kind №10 и контрольном
bare-прогоне и указание владельца продолжить работу с Claude. Проверен HEAD
`4acfcd2d505ef4d623ff88cb4f9fbd3857cbaf8d` + рабочий Claude diff; полный HEAD и
SHA-256 всех peer-файлов записаны в [result.json](B08-written-diff-review-evidence-codex-2026-10-09/result.json).
Исходники совпадают с kind №10 и bare до и после ревью.
Файлы Claude и `internal/aprime/application` не редактировались.

**Решение: результаты прогонов подтверждены по сохранённым артефактам;
срез пока не рекомендован к приёмке из-за WD-01.** Есть воспроизводимый ложный
отказ нового `writtenDiff`. Узкая нормализация проверена через overlay;
в рабочие исходники исправление не внесено. Следующий владелец — Claude:
[задание](TASK-claude-b08-written-diff-and-report-2026-10-09.md).

## Scope и основание

Прочитаны текущие `conformance/b08ext/{ambiguity,api,concurrency,controllers,
admission,create}_test.go`, их изменения, helpers `protected`, `scope`,
`ownEntry`, `otherEntries`, K13 migration и её success criterion, runner и
сохранённые baseline/mutant/cleanup/gate logs. Рассмотрен не только diff к HEAD,
но и уже закоммиченный WIP ambiguity-код в контексте его callers.
Во время ревью появился итоговый
[отчёт Claude](B08-AMBIGUITY-claude-2026-10-09.md); он также прочитан,
включая отмеченные автором R1–R4 и неперезапущенные admission mutants.

Локальные инструкции: `AGENTS.md`, `handoff/START-HERE.md`, skill
`review-a-prime` и entity-comments. TARGET-основание: проект ADR SecureWorkload
ред. 5, контракт ред. 5.4 (К13 и К15 приняты отдельно), план B3 gates.
Wire-наблюдения не являются реализацией Guard/PEP, B09, hold/release,
авторизации или включением B3.

## WD-01 — добавление допустимой ревизии всё ещё даёт ложный отказ

`WD-01 | P2 | confirmed (actual helper, recorded snapshots, offline overlay) | conformance/b08ext/controllers_test.go:121@4acfcd2+WIP, ambiguity_test.go:44 | written.annotations отсутствует; after.annotations содержит только deployment.kubernetes.io/revision=1; собственный managedFields entry прежний, прочий manager kube-controller-manager | ожидалось writtenDiff="" → фактически непустой diff: annotations:null против annotations:{} | заявленная область kind-oracle: допускаются controller status/RV/revision без изменения защищённых полей | TestReviewWrittenDiffRecordedControllerRevision, recorded-transition-red.txt, exit 1 | нормализовать пустой остаток annotations в kind-ветке сравнения, добавить детерминированный regression test`

Использованы **два настоящих снимка из kind №10**:

- `kind/baseline.txt:14`: A-01 Create answer, RV `505`, annotations отсутствует;
- `kind/baseline.txt:17`: snapshot before migration того же UID, RV `516`,
  annotations содержит только ревизию `1`.

Fixture extracts: [Create](B08-written-diff-review-evidence-codex-2026-10-09/recorded-create.json),
[последующий snapshot](B08-written-diff-review-evidence-codex-2026-10-09/recorded-settled.json).
Spec, UID, labels, ownerReferences и собственная запись совпадают. Прочая
запись — `kube-controller-manager/Update/status`. После `controllerScope`
получаются `nil` и пустая карта; `reflect.DeepEqual` считает их разными.
[Красный лог](B08-written-diff-review-evidence-codex-2026-10-09/recorded-transition-red.txt)
печатает обе стороны и `foreign entries null`.

Это подтверждение дефекта helper на записанном controller-переходе, **не**
новый live-сбой `TestConcurrentCreate`. Kind №10 действительно зелёный:
этот переход не попал между его ответом Create и немедленным GET. Причина
падения №9 остаётся гипотезой из его NOTE: старый тест не напечатал
разошедшиеся поля. Нельзя задним числом объявить, что №9 доказанно упал
именно по WD-01 или только по resourceVersion.

Минимальный экспериментальный fix нормализует пустую карту annotations в
обоих projected scopes **внутри kind-ветки `writtenDiff`, после раннего
возврата bare-ветки**. `protected`, весь spec, own entry и фильтр foreign
entries сохраняются. Код эксперимента — в
[reproduce.py](B08-written-diff-review-evidence-codex-2026-10-09/reproduce.py).
Overlay с этим fix даёт зелёный recorded transition и все 11 controls.
Если владелец выберет нормализацию общего `controllerScope`, нужно отдельно
сохранить строгость bare-сравнений: этот helper вызывается также вне
`writtenDiff`, например в scope oracle двух Update. Нормализация внутри
kind-ветки — более узкий вариант.

## R1/R2 и AD-01 — проверки и точность отчёта

R1 проверен по коду и живым replan traces из сохранённого kind №10:
два вызова с 2 re-plans, один с 3, затем успех. При перестроении сохраняются
tests UID/RV/own entry и полная проверка `checkMigration`; возвращаются bytes
именно успешной миграции. Bound 10 означает 10 re-plans после первой отправки,
то есть максимум 11 migration requests. Это fixture-подготовка, а не
production разрешение retry после неопределённого dispatch. Generic
422/Invalid без causes не доказывает конкретную причину отказа; текущий код
проверяет собственную запись, spec и UID, затем ограниченно пробует новый
план. Отдельного воспроизводимого дефекта R1 в этом ревью не получено.

R2 строит migration по `settled`-снимку и проверяет тот же полный K13
success criterion; принятая shape/denial-проверка не удалена. A-01 зелёный
в сохранённом kind baseline. Admission mutants AL-01/AL-02 и прежние шесть
на новом source hash не перепроверялись ни Claude, ни этим Codex review;
это остаётся явным ограничением mutation evidence, включая общих callers R1.
Числа «9 из 15 / 10 из 21» для выбора replan bound в комментарии не имеют
атрибутированного run evidence; использовать их как приёмочное измерение
нельзя без ссылки на исходный лог.

`AD-01 | P3 | confirmed (report versus actual send path) | handoff/B08-AMBIGUITY-claude-2026-10-09.md:68@4acfcd2+WIP | concurrent race | ожидалось точное описание wire preparation → отчёт говорит, что все тела сериализованы заранее; фактически json.Marshal выполняется в send после barrier | воспроизводимость concurrency claims | concurrency_test.go:56–57, api_test.go:85 | написать: тела собраны до barrier, сериализация выполняется каждым send после release`

Это ошибка описания, не воспроизведённая data race: карты в текущих пробах
после подготовки не изменяются. Барьер горутин и sample distributions сами
по себе не доказывают overlap всех серверных запросов или все interleavings.

## Проверка отрицательной ветки foreign manager

Исходный `writtenDiff` **отвергает** appended managedFields entry
`review-foreign-writer/Update/status` при прежнем spec/UID/annotations/own
entry. Контроль выполняется на одинаково нормализуемых snapshots, чтобы
другая причина отказа не скрывала работу фильтра. Этот кейс прошёл с `-race`.
Overlay-мутант убирает только `&& len(foreign) == 0` из success condition:
отрицательная проверка падает с `diff present=false, want true`, exit 1,
сборка успешна. [Лог](B08-written-diff-review-evidence-codex-2026-10-09/foreign-manager-mutant.txt).

Таким образом, эта ветка теперь **проверена Codex офлайн**, включая мутант.
В исходном пакете Claude такой regression test ещё отсутствует, и live
посторонняя запись не наблюдалась. В принятом отчёте эти уровни проверки
нужно разделить. ManagedFields manager — проверяемая здесь метка, а не
доказательство authenticated автора; эта лабораторная проверка не заменяет
audit/provenance и production trust gate.

## ET-01/ET-02 — узкий typed-500 predicate перепроверен

Рекомендованная в прежнем
[ревью](REVIEW-codex-b08-etcd-timeout-proposal-2026-10-08.md) правка теперь
реализована: HTTP 500, `Status/v1/Failure`, числовой body code ровно `500`,
точный message и absent/empty-string reason. `reason:0/null` не принимается.
`bEtcd` включён в тот же путь late A, full scope и generation +1; второй B
не отправляется. B/A UID/RV остаются замороженными. Отдельные count/label/NOTE
не смешивают класс ответа с наблюдённым состоянием.

Настоящий `TestEtcdTimeoutPredicate` прошёл в собственном offline package
run с `-race`. Дополнительно повторены восемь prepared predicate mutants:
каждый собрался и погиб на ожидаемом отрицательном примере; recorded positive
control зелёный. [Собственный лог](B08-written-diff-review-evidence-codex-2026-10-09/predicate-mutants.txt).
ET-01 закрыт в пределах wire-test classifier; ET-02 hazard предотвращён.
Это не live-проверка typed-500 ветки полного B/A scenario: ни в kind №10,
ни в контрольном bare typed-500 не встретился.

## Аудит peer evidence и точные границы отчёта

Запускаемый [audit.py](B08-written-diff-review-evidence-codex-2026-10-09/audit.py)
сверяет raw logs, result.json, current source hashes, память и mutant
diagnostics. [Результат](B08-written-diff-review-evidence-codex-2026-10-09/peer-evidence-audit.json).

| Проверка Claude | Подтверждённый результат |
|---|---|
| kind №10, полный пакет с `-race` | baseline exit 0; **19 top-level PASS + 2 subtest PASS**, 0 SKIP |
| Контрольный bare, `-race -skip '^TestAdmission'` | baseline exit 0; **10 top-level PASS + 2 subtest PASS**, 3 controller SKIP; **6 admission-тестов исключены командой** |
| Циклические пробы | timeout, Create/Delete, wide Create/Update и двухсторонние Create/Update — по 200 раундов; остальные тесты не повторялись 200 раз |
| m1: late A без UID/RV | exit 1; round 2: `B and late A both succeeded on one UID/RV` |
| m2: Create через Apply | exit 1; round 0: `409 Conflict/FieldManagerConflict` вместо `201/AlreadyExists` |
| m3: wide Update без RV | exit 1; `two requests succeeded: 0 and 1` |
| Cleanup обоих стендов | down exit 0, state dir removed true; подтверждающие cleanup logs сохранены |
| Атрибуция | current hashes = kind №10 hashes = bare hashes; source-before = source-after |
| Sleep/memory | runner host_suspended=false у обоих; kind минимум MemAvailable `4686568 kB` (≈4,47 GiB), SwapFree `2097152 kB` во всех сохранённых samples |

Мутанты m1–m3 исполнялись **только на kind, без `-race`, с лимитом 30 раундов**
и завершились раньше лимита. Их failure diagnostics не являются ошибками
сборки. M2 доказывает обнаружение подмены POST на Apply по иному wire-ответу;
этот конкретный лог не доказывает успешное перезаписывание старого UID.
Bare admission исключён по принятому runner scope, а не прошёл со SKIP.
Два top-level PASS (`TestPreconditionRefusalPredicate`,
`TestEtcdTimeoutPredicate`) — офлайн, их не нужно считать live-пробами.

Timeout classes kind №10: `B 200/A409` — 95; `B504 applied/A409` — 27;
`B504 not applied/A200` — 77; `untyped500 applied/A409` — 1.
Bare: соответственно 137, 19, 43, 1. Выборка подтверждает наблюдаемые
неопределённые ответы и взаимное исключение этих конкретных изменяющих
Update. Она не доказывает все interleavings или окончательное отсутствие
всех возможных поздних запросов.

## Наблюдённые проверки Codex

| Команда/эксперимент | Exit / наблюдение |
|---|---|
| `python3 -I handoff/B08-written-diff-review-evidence-codex-2026-10-09/audit.py` | 0; peer evidence assertions прошли |
| `python3 -I handoff/B08-written-diff-review-evidence-codex-2026-10-09/reproduce.py` | 0; все ожидаемые результаты ниже совпали, sources unchanged |
| Actual writtenDiff на recorded Create→controller snapshot, `-race` overlay | **1**, подтверждён WD-01 |
| 11 deterministic controls: bare equality/RV, kind equality/status/RV/revision, foreign/own entry/spec/labels/UID/annotation | 0 |
| Foreign-check mutant | **1**, ожидаемая failure diagnostic |
| Overlay-only normalization + те же regression/controls | 0; исправление ещё не внедрено |
| `go test -buildvcs=false -race -tags b08 -count=1 -v ./conformance/b08ext`, endpoint пуст | 0; **2 offline PASS, 17 live SKIP**; SKIP не evidence live успеха |
| `python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-08/predicate-mutants.py` | 0; 8 mutants killed, predicate baseline 0 |
| `GOCACHE=/tmp/diplom-go-cache go vet -buildvcs=false -tags b08 ./conformance/b08ext` | 0 |
| `git diff --check` | 0 |

Go: `go1.27.1 linux/amd64`. Cluster повторно **не запускался**. Собственный
пакетный прогон и writtenDiff overlays использовали `GOCACHE=/tmp/diplom-go-cache`.
Широкий repository gate не повторялся: прочитан peer `gate.txt`. Там build,
оба vet и gofmt дают 0; оба полного test-прогона дают 1 в незавершённом
`internal/aprime/application`, включая detached-observation test. Этот
красный общий гейт не закрыт и не превращён в зелёный исключением пакета.
Checkpoint Codex объясняет WIP, но не заменяет его будущее исправление.

После Claude fix требуется новый hash-bound evidence и independent recheck.
Не закрыты WD-01, owner regression tests, итоговый отчёт, общий repository
gate и ранее открытые production B08/B3/B09 gates. Отсутствие других findings
в этом ревью не является доказательством отсутствия ошибок.
