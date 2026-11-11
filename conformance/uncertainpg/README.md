# Go-адаптер записи неопределённого исхода

**AS-IS, prototype:** `internal/adapters/postgresql/uncertaintywriter` вызывает
закреплённый SQL `record_dispatch_uncertainty` из **5735b4f**. Поддерживается только
первая Attempt: Executing/v2 при Effect/v3 → Indeterminate/v3 при Effect/v4.
SQL сам выводит состояние и journal Input. Полный `AttemptStore`, generic Advance,
процессы Controller/Executor и production composition root этим не реализованы.

**TESTED:** PostgreSQL 18.6, Go1.27.1, pgx5.11.0; **21 live case / 22 PASS
receipts**, **5/5 live controls + 1/1 driver cleanup control**, 26 PASS receipts
нового root unit suite. Общие проверки **16/16**, 20 тестируемых root packages.
Ревью авторское; независимое ревью Reviewer предстоит.

## API и транзакция

`New(*sql.DB, application.StoreIdentity)` не выполняет I/O. Владелец пула задаёт
реальный LOGIN, primary routing, TLS, deadline и pool lifecycle. `Command` —
узкий DTO этого prototype adapter, не новый consumer-owned application port:
до подключения процесса потребуется отдельный прикладной контракт.

`RecordDispatchUncertainty(ctx, Command) error` принимает полный AttemptKey,
GateKey, AttemptID и ожидаемые версии Operation/Effect/Attempt. Native lowercase
UUID без aliases, положительный epoch, непустой trimmed worker, SQL integer
store versions. Другой store pin, неподдержанные версии или некорректный запрос
отклоняются до I/O. Числа **3/2** фиксируют поддержанный SQL prefix, не подменяют CAS:
SQL заново сравнивает их с сохранёнными записями.

Для допустимого запроса создаётся свежая READ COMMITTED transaction:

1. Явные `SET TRANSACTION READ WRITE`, `SET LOCAL synchronous_commit=on`,
   `lock_timeout=4s`, `idle_in_transaction_session_timeout=10s`.
2. Один фиксированный parameterized SELECT, **16 bindings**, без caller state,
   proof, event, aggregate или caller-owned transaction.
3. Проверка command tag: одна строка; затем COMMIT и повторная проверка ctx.
   До попытки COMMIT ошибочная ветвь закрывается через rollback.

`ReadOnly:false` в проверенной версии pgx наследует default access mode, поэтому
явный `SET TRANSACTION READ WRITE` обязателен. Live LOGIN специально настроен на
READ ONLY / SERIALIZABLE / synchronous_commit=off. Observer считывает настоящий
профиль сервера **перед бизнес-вызовом**: RW/RC/on, 4s/10s, ожидаемый SESSION_USER.
SQL отдельно проверяет этот профиль и actual LOGIN/scoped write authority.

Nil подтверждает только commit metadata. `ErrUnconfirmed` возвращается при
ошибке попытки COMMIT либо замеченной отмене после успешного COMMIT, включая
консервативную классификацию известного deferred SQL-отказа. Исходная причина
сохраняется для `errors.Is`/`errors.As` и SQLSTATE. Остальные ошибки также не
содержат восстановленного server snapshot и не разрешают слепой повтор.

Адаптер не повторяет business call. `database/sql` может повторять получение
соединения/Begin до него. Unit negative tests отдельно подают ErrBadConn в call
и COMMIT; вызов не дублируется. После неопределённого результата caller использует
новое scoped чтение, а решение о дальнейшей работе принимает отдельно.

## Что проверено в PostgreSQL

Каждый case использует отдельную cloned DB и настоящие LOGIN. Read recovery
идёт через отдельную роль **только с read capability**, существующие
`attemptreader.Reader` и `AttemptQueryService`. Writer pool ограничен одним
соединением; после каждой ветви проверяются его доступность и возврат LOGIN
defaults. Это обнаруживает оставленную transaction и утечку SET LOCAL.

Проверены Create/Update, local-ID collision другого store, closed gate,
cancelled/superseded Operation, explicit replay, чужой LOGIN, отсутствующий
write grant, stale Operation CAS, expired/replaced claim, новый recovery worker,
ошибка journal INSERT, неверный physical parent и retired registration.

| Ветка завершения | Сохранённое состояние | Ошибка адаптера |
|---|---|---|
| Нормальный COMMIT | Indeterminate | nil |
| Driver делает настоящий ROLLBACK вместо COMMIT, затем error | Executing | ErrUnconfirmed + injected cause |
| Driver возвращает error после настоящего COMMIT | Indeterminate | ErrUnconfirmed + injected cause |
| Отмена ctx после настоящего COMMIT | Indeterminate | ErrUnconfirmed + context.Canceled |
| Driver меняет sync off перед COMMIT, deferred trigger отказывает | Executing | ErrUnconfirmed + PIA04 |
| Отмена во время подтверждённого parent-lock wait | Executing | context.Canceled, COMMIT не вызван |

Driver faults меняют только завершение **реальной** pgx transaction, не SQL rows,
credentials или доказательства. TCP не обрывается. После этих ветвей read
восстанавливает полный typed Work; Executing и Indeterminate остаются
нетерминальными, сохраняют MayHaveBeenSent и запрещают same-Effect retry.
Отдельная попытка повторить уже сохранённую запись получает PDU02 без изменения
таблиц. Новый worker/epoch не переписывает прежний journal prefix.

Оператор независимо сравнивает полный footprint всех 16 таблиц: одна Attempt,
один Effect counter и одна journal entry. Все поля нового Input сверяются с
Go-представлением, прежний prefix и соседние записи неизменны. Actor проверяется
против отдельно полученного LOGIN OID, worker, epoch и интервала времени сервера.
OID в JSON PostgreSQL имеет строковое представление; это не произвольное число
или значение из caller DTO.

Каждый PG run сохраняет три server receipts: actual body SHA/owner/definer/
volatility/search_path/EXECUTE для двух uncertainty functions и Attempt read API.
Остальные зависимости закреплены source SHA и журналом установки template.

## Воспроизведение

Из корня, с локальным Go/Docker и заранее имеющимся закреплённым image:

```sh
python3 -I -B conformance/uncertainpg/run.py --output /tmp/aprime-uncertain-go-new
python3 -I -B conformance/uncertainpg/run.py --variant ignore_commit_error --output /tmp/aprime-uncertain-control-new
python3 -I -B conformance/uncertainpg/review.py --output /tmp/aprime-uncertain-cleanup-new
python3 -I -B conformance/uncertainpg/verify.py --output /tmp/aprime-uncertain-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-UNCERTAINTY-WRITER
```

Output directory всегда новый. Runner сам создаёт/удаляет pinned PG container и
volumes; нет пользовательского endpoint, ports, mounts, network или image pull.
Image: `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Fixture helpers работают до SQL и не имеют credentials. Baseline без разрешения
runner не пропускается как SKIP, а завершается ошибкой. Root tests не запускают
этот отдельный module и не скачивают pgx; root dependencies не изменены.

Пять live variants: наследование READ ONLY, отсутствие sync-on, скрытый COMMIT
error, неверный Attempt CAS binding, скрытая отмена после COMMIT. Контроли
READ ONLY, sync-on и CAS ловят отказ корректному запросу; fault controls ловят
нарушение error contract, не выдуманный unsafe Kubernetes effect. Cleanup
control через overlay снимает rollback и должен упасть на незакрытой transaction.
Build errors, race, panic, SKIP, timeout или неверная причина не считаются kill.

## Границы и дальнейшая работа

Go writer не добавляет authority к SQL и не проверяет криптографию. Guard/Dispatch
prefix остаётся operator fixture; second Attempt, generic Advance/retry,
production enrollment/immutability, C5/holds, Witness/PEP, Kubernetes/Argo и HA/WAL
не проверены этим срезом. Local trust не испытывает TLS/password. Driver и
composition root доверены; вызывающий задаёт ctx/deadline, защищает pool и LOGIN.

Deferred SQL profile guard сохраняет известный bypass через SET CONSTRAINTS
IMMEDIATE; этот adapter держит свою transaction закрытой от caller и не меняет
sync после вызова. Это не защита от скомпрометированного driver/DB owner.
Авторское ревью и checksum auditor не заменяют независимый review.

Следующий безопасный шаг — прикладной сценарий классификации с consumer-owned
портом и тем же read/error contract; универсальный SQL Advance расширять отдельно.
