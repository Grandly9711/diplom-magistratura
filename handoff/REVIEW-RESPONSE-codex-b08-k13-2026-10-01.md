# Ответ Codex: принятый К13, recreated UID и live B08

Дата: 01.10.2026. Владелец пакета: Codex. Skills: `implement-a-prime`, `review-a-prime`.
Git HEAD: `3d18210cdfece2fca0339529c3707b28e7fe1352`, работа в незакоммиченном дереве.
Основание: явное принятие К13 владельцем в переписке,
[ревью D1/D5 Claude](REVIEW-claude-b08-d1-d5-2026-10-01.md) и контракт редакции 5.

**Сданный wire-кандидат: POST → условная миграция → полный SSA Update без replicas.
Codex наблюдал 21 live PASS и 33 offline PASS на bare v1.37.0, exit 0, без SKIP.
Полный B08/B3 не закрыт.** Production-код, go.mod/dependencies, контракт Claude,
его скрипты и принятые ADR не менялись. Own draft ADR записывает отдельное принятие
К13 и границу C5; это не принятие остальных решений проекта.

## Изменения пакета

- `conditional_ssa_test.go`: Create теперь POST коллекции с manager executor.
  Каждая нормальная история получает отдельную миграцию перед Update; отказ
  миграции не продолжает Update. Добавлены занятое имя, stale UID/RV/replay
  миграции, сохранение другого manager, чужой sidecar, варианты replicas и
  `recreated_current_rv`. Прежние D2–D5 и обе замороженные Update-трассы сохранены.
- `ownership_migration_test.go`: fixture serializer выбирает единственную
  поддержанную запись executor основного Deployment; JSON Patch проверяет
  UID/RV, всю запись и Update operation, заменяет её на Apply и удаляет своё
  replicas ownership **при наличии**. Неоднозначные/неполные данные дают error
  до I/O. Snapshot и patch не alias друг друга. Oracle migration проверяет spec,
  protected metadata и все managedFields, кроме bookkeeping order/time.
- `migration_body_test.go`: 21 offline snapshot fixture, включая другой manager
  перед своим, status subresource, отсутствующее replicas ownership, повтор Apply,
  duplicate executor, неверные/неполные UID/RV/API/fields.
- `update_body_test.go`: полный intended template без replicas, только UID/RV из
  наблюдения; чужие поля/status/managedFields не импортируются, template не мутируется.
- README и handoffs: точный протокол, bare opt-in для positive replica controls,
  команды, сохранённые evidence и границы; own ADR/B08 status синхронизированы.

Replacement в обоих recreated случаях создаётся POST и тоже мигрируется. Новый
подслучай подставляет **текущий RV этого replacement**, оставляя старый UID:
HTTP 422 с FieldValueInvalid на metadata.uid, replacement/spec/RV сохранены.
Это отклонение через UID validation, которое не выдаётся за B09 NO_EFFECT proof.
Старые UID+RV отдельно дают 409 без FieldManagerConflict.

Replicas контроли показывают две разные ошибки буквального/неполного протокола:

- Если оставить своё владение replicas при Update, omission получает 200 и
  сбрасывает 2→1. `replicas_owned_omission` **PASS только когда обнаруживает этот
  запрещённый результат**; положительные варианты после снятия владения сохраняют
  2 без scale и 3 после scale.
- Если scale перед миграцией уже передал replicas другому manager, безусловный
  remove из текста v5 получает 422 без записи. Правильная миграция без remove
  и Update сохраняют 3. Подтверждённый V5-01/P3 передан владельцу текста в
  [read-only ревью v5](REVIEW-codex-contract-v5-2026-10-01.md).

Пять replicas cases и missing create-valid требуют дополнительного
`APRIME_B08_NO_CONTROLLERS=true`. Они могут иметь replicas 1/2/3 (missing-контроль
получает default 1 без replicas в Update body), поэтому disposable opt-in недостаточно
для заявления «Pods не запускаются». При отсутствии bare-флага они SKIP,
полное принятие пакета запрещено. В текущем manifest controllers и scheduler
отсутствуют; HPA manager моделируется настоящим запросом `/scale`, контроллер HPA
не запускается. Остальные fixtures имеют replicas=0.

## Наблюдённые проверки

Go: `go1.26.8-X:nodwarf5 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
Стандартный набор и offline probes не запускают stand. Первый запуск stand
в sandbox завершился до тестов: etcd не мог открыть socket на 127.0.0.1.
Live выполнен после разрешённой эскалации; stand каждый раз остановлен через trap.

| Команда / стадия | Exit / результат |
|---|---|
| Новый `TestFullTemplateUpdateBody` до удаления replicas из Update | 1, прежний payload включает replicas |
| Offline mutant: вернуть replicas в serializer | 1, тест ловит отличие payload; [лог](B08-k13-evidence-2026-10-01/offline-update-mutant.txt) |
| Offline mutant: отключить ownsReplicas checks/removal | 1, четыре regression failures; [лог](B08-k13-evidence-2026-10-01/offline-migration-mutant.txt) |
| `go test -buildvcs=false -tags b08 -count=1 ./conformance/kubernetes` без endpoint | 0, 33 offline PASS; live SKIP, не gate |
| `bash -n scripts/b08-disposable-stand.sh scripts/test-b08-disposable-stand.sh` | 0 |
| `bash scripts/test-b08-disposable-stand.sh` на исправленных S1 hashes | 0, все offline groups, включая отказ TERM/KILL и процесс после KILL |
| `b08-disposable-stand.sh up` / `status` | 0 / 0 на настоящих бинарниках |
| `APRIME_B08_ENDPOINT=http://127.0.0.1:18001 APRIME_B08_DISPOSABLE=true APRIME_B08_NO_CONTROLLERS=true go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes` | 0, 21 live + 33 offline PASS |
| `diff source-before.sha256 source-after.sha256`; `sha256sum --check source-after.sha256` | 0 / 0; исходники во время финального прогона не изменялись |
| `b08-disposable-stand.sh down`, затем `/proc` PID/listen checks | 0; три процесса завершены, 23791/23792/26443/18001 свободны |
| `go build ./...` | 0 |
| `go vet ./...` и `go vet -tags b08 ./conformance/kubernetes` | 0 / 0 |
| `go test -buildvcs=false -count=1 ./...` | 0, общий Go-набор |
| `gofmt -l .` | 0, вывод пуст |

Первый live этой работы дал 19/20 PASS: replacement fixture без миграции
получил self-conflict в новом UID control. Oracle не принял его за UID rejection.
Fixture исправлен и дальнейшие прогоны подтверждают отказ именно metadata.uid.
Это устранённая ошибка подготовки теста, исходный контракт К13 от неё не менялся.

## Точная редакция и evidence

Go SHA-256 финального пакета:

| Файл | SHA-256 |
|---|---|
| conditional_ssa_test.go | `6cbb9d47d738057bf8bd3496862ad8a3706d769132a835fb11689df9e4d605ae` |
| ownership_migration_test.go | `bdf8264cb12f016f6560fa46971dedf7856568b21c0c6a04bdc8ab2c37fbfca1` |
| migration_body_test.go | `f678f8b3832fcb71da5e782319630c885f4c925ee8edcd6ef59c30a0905a3883` |
| update_body_test.go | `e0b4527943f6d61ced3f8154f23f81541fae80fb36c19d870256c5725260d792` |
| conflict_oracle_test.go (не изменён) | `3b372e774ba00c8fb1d1343cf434713164e1365c87871c107ba23b3b72286cf8` |
| doc.go (не изменён) | `5fd1db8124151cc194b74910a3cf9e4eab8fd1bd8329b3ea75074fc4a3e12c42` |

[manifest](B08-k13-evidence-2026-10-01/manifest.txt),
[source-before](B08-k13-evidence-2026-10-01/source-before.sha256),
[source-after](B08-k13-evidence-2026-10-01/source-after.sha256),
[verbose log](B08-k13-evidence-2026-10-01/test-output.txt),
[exit](B08-k13-evidence-2026-10-01/test-exit.txt),
[down](B08-k13-evidence-2026-10-01/down-output.txt),
[cleanup](B08-k13-evidence-2026-10-01/cleanup-check.txt)
сохранены **вне state directory**. SHA-256 manifest:
`b9458c5c574b442c75317c0b089660420b8e4a61ce1f4f38c3fcefb175948250`;
source-before и source-after:
`cc0cb82ad2cf455e78b5d047696b4b347a73c2a1e08085ac22e7ff64138d91e1`;
test-output:
`c3beaa8510eb19338419b3a59ab0c49200eaf56a0c5016c351b9df3a2a10e5b0`.
Финальный source-after проверен после сохранения artifacts. В manifest нет токена;
fixture kubeconfig/tokens/certs не копировались и не читались в review.

S1 перепроверен на SHA-256 script `28627dcc28e6bc345ecc1abc83c8ae5252721604161490bd9b0790d9f405aff7`
и test `bb6a36848ca35aaa6bd9a9214487d424eabd256604fc7ed208c476ca94c3ce11`.
Во время прогона скрипты не менялись. Исправление принято в
[актуализации ревью stand](REVIEW-codex-b08-stand-2026-10-01.md).

## Границы и следующий срез

К13 wire request **implemented/tested**; recreated UID control и D5 **live tested**.
FSM/C5 **text reviewed**: миграция требует своего marker/hold и независимого
verified outcome. HTTP 200 harness не реализует Succeeded, Witness или hold release.

Полный B08, B09, kind/Argo, другие apiserver версии, webhooks/PSA, настоящие
controllers/HPA, совместная отправка двух Update, SQL release/dispatch,
I31/DSSE, finalizer и late migration reconciliation **open / not run**.
Принятый К13 не расширяет область B3 на metadata mutation автоматически.

Следующий владелец: Claude — исправить V5-01 в контракте и независимо проверить
этот пакет на точных source hashes. Во время сдачи появился его отдельный
[B08-ext](B08-EXT-claude-2026-10-01.md) по пункту 3: Create/Create с историей UID
через delete, concurrent изменяющие frozen Update с барьером, PSA на реальном
restricted Pod. Заявленные результаты прочитаны, но код/артефакты ext независимо
на момент сдачи К13 ещё не были проверены и в наши 21 PASS не входят.
Последующее [read-only ревью Codex](REVIEW-codex-b08ext-2026-10-01.md) воспроизвело
baseline/мутанты и передало Claude EXT-01/EXT-02. Наши AlreadyExists,
последовательная отправка и Deployment с replicas=0
не подменяют эти кейсы.
После [ответа Claude](REVIEW-RESPONSE-claude-b08ext-2026-10-01.md) выполнена
[перепроверка на новых хэшах](REVIEW-codex-b08ext-recheck-2026-10-01.md):
EXT-01 и EXT-02 закрыты, baseline с -race и 200+200 раундами PASS,
четыре мутанта FAIL, первый/поздний К13 body совпали. B08/B3 остаются открытыми.
Контракт v5 SHA-256 после работы прежний `a722c040…`. Коммит/push не выполнялись.
