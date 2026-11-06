# Codex: прикладной сценарий DispatchUncertain

Дата: 18.10.2026. Base HEAD: `5735b4f`. Статус: **реализовано и проверено автором**,
без независимого ревью Claude и без нового коммита. Требует предыдущего
незакоммиченного среза `uncertaintywriter` / `uncertainpg` (его 750 файлов сохранены
побайтно). Владелец попросил продолжить работу; текущий запрос не содержал слова
о коммите. Чужие `qodana.yaml` и WIP Claude не изменены.

## Результат и критерий

`uncertainty.Service.Record` получает проверенный снимок через `AttemptReader`,
проверяет поддерживаемую первую Executing-попытку и Operation, вычисляет
`DispatchUncertain` настоящим Go-агрегатом и передаёт прочитанные версии своему
consumer-owned writer. Bridge вызывает существующий database/sql writer.
SQL повторно проверяет авторизацию, принадлежность, lease, claim, CAS и journal
в транзакции. После ошибки writer или наблюдаемой отмены после вызова возвращается
нулевой Effect; никаких автоматических повторов или recovery-read нет.

Критерий: подтверждённый вызов возвращает переход, равный свежему чтению БД;
ошибка не выдаёт результата, а отдельное чтение сохраняет неопределённость
отправки и запрет новой попытки. Смена версии/claim между чтением и записью не
теряет изменения. Запись допускается для cancelled/superseded и closed gate.

Новые runtime-пути:

- `internal/usecases/uncertainty/service.go`: Request/Commit, порт Writer, Service.
- `internal/adapters/postgresql/uncertaintyport/adapter.go`: bridge к прежнему
  `uncertaintywriter` с точным сохранением всех полей и ошибок.
- `conformance/uncertaintyflowpg/`: отдельный pgx-модуль, disposable runner,
  наблюдатели вызовов, полномочий, interleaving и полного footprint.

Прикладной слой вынесен в `internal/usecases`: первоначальное размещение внутри
`internal/aprime` расширяло inventory старого frozen runner. Его read-only auditor
отказал; перенос нового пакета восстановил auditor без правок старого среза.
Зависимости остаются направленными к application/domain, не к PostgreSQL.

## Наблюдаемые проверки

Образ PostgreSQL закреплён в локальном README. PG **18.6**, Go **1.27.1**,
pgx **5.11.0**. Root go.mod не менялся. Каждый живой бинарник собран с `-race`.
Все три стенда: сеть none, без портов/mounts, без сна хоста; cleanup успешен.

| Evidence | Команда / результат | Exit runner / внутренний test |
|---|---|---|
| `run1-baseline` | `run.py`, 20 сценариев, 22 PASS receipts, 7.385 с | 0 / 0 |
| `run2-op-cas` | `run.py --variant wrong_operation_cas`, Create отвергнут PDU02, 4.228 с | 0 / 1 |
| `run3-attempt-cas` | `run.py --variant wrong_attempt_cas`, Create отвергнут до SQL, 4.290 с | 0 / 1 |
| `controls1` | `review.py`, первые 3 контроля приняты, четвёртый отклонён из-за ожидания текста | 1 / 1 |
| `controls2` | `review.py`, 9/9 точных семантических падений | 0 / 1 каждый |
| `common` | `verify.py`, build, vet, gofmt, race, 12 старых аудиторов, nested-module vet: 17/17 | 0 / 0 каждый |

Команды запуска и границы — `conformance/uncertaintyflowpg/README.md`; точные
аргументы каждого процесса, версии, хэши и exits — в JSON evidence. Все runtime
и Go-тестовые исходники одинаковы во всех трёх живых запусках. Зафиксированы
9 server receipts: body SHA/owner/ACL/volatility/search_path трёх установленных
функций в каждом стенде, а не только ожидаемых файлов миграций.

Root race: **21 пакет с тестами**, **43 PASS receipts нового сервиса**.
Старый опциональный `TestGroovyRuntimePreservesShellCommand` — единственный test
SKIP; успешным не считается. Overlay-мутанты не меняют рабочие исходники.

Живые тесты читают независимыми LOGIN, используют настоящий сервис и writer,
сверяют полный typed snapshot и 16 таблиц оператором. Driver faults выполняют
реальный rollback/commit до искусственной потери результата. Изменение CAS/claim
выполнено оператором после чтения и до записи; это точное stale-read interleaving,
не эксперимент на конкурентную нагрузку. Нет симуляции сетевого разрыва TCP.

## Авторское ревью

Проверены границы zero-result, read validation, отмена до/после вызова, loss before/
after COMMIT, отсутствие бизнес-повторов, scope/claim/parent, CAS и неизменность
prefix/соседних строк. `ErrWriteUnconfirmed` намеренно консервативен: даже известный
SQL-отказ сохраняет этот маркер вместе с исходной причиной. Это не классификация
«точно была запись» и не основание для повторной отправки. Caller может отдельно
прочитать историю; уже Indeterminate возвращает ErrUnsupported до нового writer.

`US-01 | P3 | confirmed, fixed | conformance/uncertaintyflowpg/review.py |
подмена DispatchUncertain на DispatchCommitted | ожидалось 'invalid attempt
transition', фактически 'invalid effect attempt transition' | runner не должен
принимать неправильную причину отказа | controls1/wrong_event.jsonl | исправлено
только ожидаемое сообщение; controls2 9/9`.

Отклонённый `controls1` сохранён вместе с точной старой копией review.py. Первые
три удачных проверки этого запуска не добавлены к итоговым 9. Runtime не менялся.
Блокирующего контрпримера в рассмотренном профиле не найдено; это **авторское**,
не независимое ревью. Одноимённые поля bridge проверены успешным live-путём,
отдельными ошибками CAS и отрицательными scope/parent-сценариями.

## Что остаётся открытым

Поддерживается только первый Executing-prefix (Effect v3 / Attempt v2), который
пока создаёт fixture-оператор. Полный Advance/AttemptStore, production SQL schema,
Guard/dispatch writers, Executor/Controller, C5 hold, криптография и Argo CD этим
не реализованы. Уже отправленный запрос не отзывается. Успех сервиса подтверждает
запись неопределённости, не результат Kubernetes. Caller владеет credentials,
пулом, deadlines и recovery-policy; typed nil порты — ошибка composition root.

Следующий узкий срез: получение receipt → Verifying с атомарным journal и CAS,
без превращения ответа API в доказательство результата. Для ревью Claude
подготовлен `MESSAGE-codex-to-claude-uncertainty-service-2026-10-18.md`.
