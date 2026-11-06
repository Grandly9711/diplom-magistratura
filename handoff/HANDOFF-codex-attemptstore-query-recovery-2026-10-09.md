# Codex: AttemptStore query recovery — завершено 14.10.2026

Срез начат 09.10 и восстановлен после прерывания 14.10. Код и проверки
завершены в рабочем дереве над `9df2f0c7da47c060d64d21b72e39e38f82894b80`.
Статус нового набора **unreviewed**: ревью Claude от 09.10 явно исключало этот
WIP. Набор использует модель хранилища; PostgreSQL-adapter отсутствует.

## Поведение и изменённые файлы

`conformance/attemptstore/query_recovery.go` экспортирует
`RunQueryRecovery(t, RecoveryFactory)`. Adapter передаёт существующие fault
hooks, independent `Inspect` и переоткрытие клиента над тем же хранилищем.
Отсутствие обязательного hook или ошибка setup завершают тест отказом.
`query_recovery_test.go` подключает набор к mutex-модели через существующую
`recoveryModelFixture`. Production application-код и интерфейс query не менялись.

28 конечных сценариев проверяют:

- 18 сочетаний commit до записи / потерянного ответа после записи, transport /
  cancellation / deadline errors и пустой / отменённой / NO_EFFECT предыстории.
  После переоткрытия ошибка первого чтения сохраняет error identity и нулевой
  результат; следующее успешное чтение показывает фактический исход commit.
  Запрошенная историческая Attempt и соседний scope сохраняются.
- Восемь изменений Operation после первого успешного чтения: пять неактивных
  состояний, неизвестное состояние и два флага отмены/supersession. Текущий и
  второй переоткрытый клиент видят новую версию; прежний detached result
  сохраняется. UNKNOWN и `may_have_been_sent` не исчезают при отсутствующем ID.
- Смена worker/epoch отвергает прежний полный key с нулевым результатом;
  новый key позволяет прочитать прежнюю UNKNOWN Attempt.
- Несогласованный accepted context после успешного чтения приводит к ошибке
  и нулевому результату через существующий привилегированный `SetOperation`.

Каждый query вызывает одну load и ни одного commit на границе service → port.
`Inspect` сравнивает полные записи после чтения независимо от результата query.
`NotRecorded` означает только отсутствие ID в данном чтении и не разрешает retry.
README и package doc описывают подключение adapter и ограничения этих проверок.

Одновременно завершён ответ на независимое ревью старого store-контракта:
[AP-01/AP-02](REVIEW-RESPONSE-codex-ap01-ap02-2026-10-14.md).
`suite.go`/`suite_test.go` добавляют обязательный `SetPlacement` и три
отрицательные проверки Placement при commit со свежими CAS tokens. Эта правка
отдельно требует перепроверки рецензентом.

## Наблюдавшиеся проверки

Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
Команды, exit codes, время и source hashes сохранены в
[evidence](STORE-QUERY-codex-2026-10-09-evidence/README.md).

| Проверка | Результат |
| --- | --- |
| Query recovery baseline с `-race -count=1 -v` | exit 0, 28 конечных сценариев PASS, 0 FAIL/SKIP |
| Query mutation runner, повтор 14.10 | exit 0, `accepted: true`, 12/12 нарушений обнаружены по named FAIL и ожидаемой диагностике |
| Store-контракт после AP-01, повтор 14.10 | exit 0, `accepted: true`, 32/32 нарушений обнаружены; baseline core/store под `-race` зелёный |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...`, также `-tags b08` | exit 0 |
| `go test -buildvcs=false -count=1 ./...` | exit 0 вне sandbox |
| `go test -buildvcs=false -race -count=1 ./...` | exit 0 вне sandbox |
| `gofmt -l .`, `git diff --check` | exit 0, пустой вывод |
| Синтаксис каждого `minikube.sh` / `scripts/*.sh` | exit 0 |
| Fake-command tests: minikube context, pipeline context, disposable stand, kind stand | exit 0 у всех четырёх |

Первый общий test и test-race в sandbox дали exit 1: существующие `httptest`
не смогли открыть локальный TCP-порт (`socket: operation not permitted`). Эти
логи сохранены; повторены только две не прошедшие команды, вне sandbox.
В обоих mutation runs baseline зелёный, каждый mutant дал semantic failure,
не compilation error или data race; 26 Go hashes до/после совпадают с текущими
исходниками. Manifest общего гейта также неизменен во время каждого прогона.

## Статус и следующая задача

- **Implemented/tested на модели:** чтение фактической proposal после потери
  ответа, закрытые Operation, история и UNKNOWN, scoped claim metadata,
  нулевой результат при ошибке, отсутствие повторов/commit на границе порта.
- **Open:** независимое ревью нового query recovery набора и AP-01 fix.
- **Open (AP-02):** точные event seeds и восстановление Effect через replay.
  Snapshot не определяет исходный журнал. Это обязательный контракт до
  реализации и приёмки первого настоящего adapter.
- **Не испытаны:** PostgreSQL, process crash/WAL durability, SQL isolation,
  реальные credentials/read authorization, clock/lease expiry, Kubernetes
  fencing и live B08. Переоткрытые wrappers сохраняют общую память модели.

Следующий владелец ревью — Claude/Astra: проверить diff и воспроизвести оба
mutation runners в новых каталогах. Следующий собственный срез Codex после
ревью — контракт точных event seeds/replay для AP-02, до SQL-adapter.
Коммит и push в этой сессии не выполнялись.
