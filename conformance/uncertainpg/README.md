# Адаптер записи неопределённости

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Адаптер передаёт в SQL ожидаемые версии и область незавершённой работы. Клиент получает результат фиксации перехода для точной попытки.

**Что проверить**

Устаревшая версия должна вызвать отказ. После неясного ответа состояние устанавливается повторным чтением.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Идентичность и версия | Идентификатор операции объединяет работу, идентификатор попытки выделяет один запуск. Версия помогает отличить повторное чтение от нового перехода. |
| Журнал эффекта | Запись перехода показывает, что сохранила БД. Неопределённый внешний эффект требует сверки состояния перед следующим решением. |

Реализация · [writer.go · New](../../internal/adapters/postgresql/uncertaintywriter/writer.go#L54)

Проверка или материалы · [run.py · main](run.py#L66)

[Определения](../../docs/wiki/entities.ru.md#attempt) · [Алгоритм](../../docs/wiki/workflows.ru.md#states)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/uncertainpg/run.py --help
```

<a id="record"></a>

<a id="go-адаптер-записи-неопределённого-исхода"></a>

## Go-адаптер записи неопределённого исхода

**AS-IS, прототип:** `internal/adapters/postgresql/uncertaintywriter` вызывает закреплённый SQL `record_dispatch_uncertainty` из **5735b4f**. Поддерживается только первая Attempt: Executing/v2 при Effect/v3 → Indeterminate/v3 при Effect/v4. SQL сам выводит состояние и journal Input. Полный `AttemptStore`, generic Advance, процессы Controller/Executor и production точка сборки этим не реализованы.

**TESTED:** PostgreSQL 18.6, Go1.27.1, pgx5.11.0; **21 live case / 22 PASS квитанция**, **5/5 Live Controls + 1/1 Управление очисткой водителя**, 26 PASS квитанция нового root unit suite. Общие проверки **16/16**, 20 тестируемых root packages. Ревью авторское; независимое ревью Reviewer предстоит.

<a id="api-и-транзакция"></a>

### API и транзакция

`New(*sql.DB, application.StoreIdentity)` не выполняет I/O. Владелец пула задаёт реальный LOGIN, primary routing, TLS, deadline и pool lifecycle. `Command` — узкий DTO этого prototype adapter, не новый определённый потребителем application port: до подключения процесса потребуется отдельный прикладной контракт.

`RecordDispatchUncertainty(ctx, Command) error` принимает полный AttemptKey, GateKey, AttemptID и ожидаемые версии Operation/Effect/Attempt. Native lowercase UUID без aliases, положительный epoch, непустой trimmed работник, SQL integer store versions. Другой store pin, неподдержанные версии или некорректный запрос отклоняются до I/O. Числа **3/2** фиксируют поддержанный SQL prefix, не подменяют CAS: SQL заново сравнивает их с сохранёнными записями.

Для допустимого запроса создаётся свежая READ COMMITTED transaction:

1. Явные `SET TRANSACTION READ WRITE`, `SET LOCAL synchronous_commit=on`, `lock_timeout=4s`, `idle_in_transaction_session_timeout=10s`.
2. Один фиксированный parameterized SELECT, **Связывание 16**, без caller state, proof, event, aggregate или caller-owned transaction.
3. Проверка command tag: одна строка; затем COMMIT и повторная проверка ctx. До попытки COMMIT ошибочная ветвь закрывается через откат.

`ReadOnly:false` в проверенной версии pgx наследует default access mode, поэтому явный `SET TRANSACTION READ WRITE` обязателен. Live LOGIN специально настроен на READ ONLY / SERIALIZABLE / synchronous_commit=off. Observer считывает настоящий профиль сервера **перед бизнес-вызовом**: RW/RC/on, 4s/10s, ожидаемый SESSION_USER. SQL отдельно проверяет этот профиль и actual LOGIN/scoped write authority.

Nil подтверждает только commit метаданные. `ErrUnconfirmed` возвращается при ошибке попытки COMMIT либо замеченной отмене после успешного COMMIT, включая консервативную классификацию известного deferred SQL-отказа. Исходная причина сохраняется для `errors.Is`/`errors.As` и SQLSTATE. Остальные ошибки также не содержат восстановленного server снимок и не разрешают слепой повтор.

Адаптер не повторяет business call. `database/sql` может повторять получение соединения/Begin до него. Unit negative tests отдельно подают ErrBadConn в call и COMMIT; вызов не дублируется. После неопределённого результата caller использует новое scoped чтение, а решение о дальнейшей работе принимает отдельно.

<a id="что-проверено-в-postgresql"></a>

### Что проверено в PostgreSQL

Каждый case использует отдельную cloned DB и настоящие LOGIN. Read recovery идёт через отдельную роль **только с read capability**, существующие `attemptreader.Reader` и `AttemptQueryService`. Writer pool ограничен одним соединением; после каждой ветви проверяются его доступность и возврат LOGIN defaults. Это обнаруживает оставленную transaction и утечку SET LOCAL.

Проверены Create/Update, local-ID collision другого store, closed gate, cancelled/superseded Operation, explicit replay, чужой LOGIN, отсутствующий write grant, stale Operation CAS, expired/replaced claim, новый recovery работник, ошибка journal INSERT, неверный physical parent и retired registration.

| Ветка завершения | Сохранённое состояние | Ошибка адаптера |
|---|---|---|
| Нормальный COMMIT | Indeterminate | ниль |
| Driver делает настоящий ROLLBACK вместо COMMIT, затем error | исполнитель | ErrUnconfirmed + инъекционная причина |
| Driver возвращает error после настоящего COMMIT | Indeterminate | ErrUnconfirmed + инъекционная причина |
| Отмена ctx после настоящего COMMIT | Indeterminate | ErrUnconfirmed + контекст. |
| Driver меняет sync off перед COMMIT, deferred trigger отказывает | исполнитель | ErrUnconfirmed + PIA04 |
| Отмена во время подтверждённого parent-lock wait | исполнитель | context.Canceled, COMMIT не вызван |

Driver faults меняют только завершение **реальной** pgx transaction, не SQL rows, credentials или доказательства. TCP не обрывается. После этих ветвей read восстанавливает полный typed Work; Executing и Indeterminate остаются нетерминальными, сохраняют MayHaveBeenSent и запрещают same-Effect retry. Отдельная попытка повторить уже сохранённую запись получает PDU02 без изменения таблиц. Новый worker/epoch не переписывает прежний journal prefix.

Оператор независимо сравнивает полный footprint всех 16 таблиц: одна Attempt, один Effect counter и одна journal entry. Все поля нового Input сверяются с Go-представлением, прежний prefix и соседние записи неизменны. Actor проверяется против отдельно полученного LOGIN OID, работник, epoch и интервала времени сервера. OID в JSON PostgreSQL имеет строковое представление; это не произвольное число или значение из caller DTO.

Каждый PG run сохраняет три server квитанция: actual body SHA/owner/definer/ volatility/search_path/EXECUTE для двух uncertainty functions и Attempt read API. Остальные зависимости закреплены source SHA и журналом установки template.

<a id="воспроизведение"></a>

### Воспроизведение

Из корня, с локальным Go/Docker и заранее имеющимся закреплённым image:

```sh
python3 -I -B conformance/uncertainpg/run.py --output /tmp/aprime-uncertain-go-new
python3 -I -B conformance/uncertainpg/run.py --variant ignore_commit_error --output /tmp/aprime-uncertain-control-new
python3 -I -B conformance/uncertainpg/review.py --output /tmp/aprime-uncertain-cleanup-new
python3 -I -B conformance/uncertainpg/verify.py --output /tmp/aprime-uncertain-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-UNCERTAINTY-WRITER
```

Output directory всегда новый. Runner сам создаёт/удаляет pinned PG container и volumes; нет пользовательского конечная точка, ports, mounts, network или image pull. Фото: `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`. тестовые данные helpers работают до SQL и не имеют credentials. Baseline без разрешения runner не пропускается как SKIP, а завершается ошибкой. Root tests не запускают этот отдельный module и не скачивают pgx; root dependencies не изменены.

Пять live variants: наследование READ ONLY, отсутствие sync-on, скрытый COMMIT error, неверный Attempt CAS binding, скрытая отмена после COMMIT. Контроли READ ONLY, sync-on и CAS ловят отказ корректному запросу; fault controls ловят нарушение error contract, не выдуманный unsafe Kubernetes effect. Cleanup control через overlay снимает откат и должен упасть на незакрытой transaction. Build errors, race, panic, SKIP, тайм-аут или неверная причина не считаются kill.

<a id="границы-и-дальнейшая-работа"></a>

### Границы и дальнейшая работа

Go writer не добавляет authority к SQL и не проверяет криптографию. Guard/Dispatch prefix остаётся operator тестовые данные; second Attempt, generic Advance/retry, production enrollment/immutability, C5/holds, Witness/PEP, Kubernetes/Argo и HA/WAL не проверены этим срезом. Local trust не испытывает TLS/password. Driver и точка сборки доверены; вызывающий задаёт ctx/deadline, защищает pool и LOGIN.

Deferred SQL profile guard сохраняет известный bypass через SET CONSTRAINTS IMMEDIATE; этот adapter держит свою transaction закрытой от caller и не меняет sync после вызова. Это не защита от скомпрометированного driver/DB owner. Авторское ревью и checksum auditor не заменяют независимый review.

Следующий безопасный шаг — прикладной сценарий классификации с определённый потребителем портом и тем же read/error contract; универсальный SQL Advance расширять отдельно.
