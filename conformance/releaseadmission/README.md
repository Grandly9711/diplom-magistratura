# От разрешения выпуска до допуска и Guard

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../README.md) · [Справочник модулей](../../docs/wiki/modules.ru.md)

Авторизатор проверяет подписанное разрешение и сохраняет контекст. Приёмщик сверяет его со своим запросом. Guard повторно проверяет план и попытку перед выдачей разрешения.

Сначала Authorize проверяет подписанные байты и независимо сохранённый контекст, затем Admit принимает зарегистрированное намерение. Allow проверяет попытку и актуальную политику перед разрешением Guard. Сохраните идентификаторы цели, Intent и попытки на всех трёх этапах. Проверку издателя OCI связывайте с отдельной записью admission Kubernetes по точному digest.

**Что проверить**

Проверка разрешения на образ ограничена этим выпуском. Для происхождения OCI-образа нужен зарегистрированный издатель и отдельное решение допуска.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [service.go · New](../../internal/aprime/application/releaseadmission/service.go#L161)

Проверка или материалы · [check.py · main](check.py#L371)

[Определения](../../docs/wiki/entities.ru.md#plan) · [Алгоритм](../../docs/wiki/workflows.ru.md#admission) · [Криптография и допуск образов](../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда выводит параметры стенда. Для запуска используйте отдельный каталог результата и зависимости, перечисленные в протоколе.

```sh
python3 -I -B conformance/releaseadmission/check.py --help
```

<a id="record"></a>

<a id="release-authorization--admission--guard"></a>

## Разрешение Release → допуск → Охрана

Реализован application-сценарий `internal/aprime/application/releaseadmission` и driven adapter `internal/aprime/adapters/releasestore` поверх нового SQL-профиля `014_release_context.sql`. Это интеграция с существующим disposable admission kernel `001–013`, не production upgrade, Controller или SecureWorkload CRD. Старые SQL-файлы и historical evidence не меняются.

<a id="три-действия"></a>

### Три действия

| Go API / отдельный LOGIN | Действие и SQL gateway |
|---|---|
| `Service.Authorize` / Автор | Проверяет frozen DSSE bytes и независимый Context; `record_contextual_release` атомарно сохраняет полный document, Expected, policy provenance и exact envelope/payload |
| `Service.Admit` / прием | Сверяет сохранённый Context с независимо удержанным оригиналом, заново проверяет подпись/current policy; `admit_released_intent` принимает **сохранённый** document, без replacement-document параметра |
| `Service.Allow` / Охрана | Сверяет Attempt с полным принятым контекстом, заново проверяет подпись/current policy; `record_released_guard` повторяет прежние Plan/session/observation/binding gates и записывает Allow |

`Store.Transact` выполняет каждый вызов один раз в READ COMMITTED на отдельной mTLS connection. Verifier получает DB Clock и повторно читает `clock_timestamp` после crypto. SQL заново проверяет store/domain/scope, release pin, signer material/status/validity, epoch и signed expiry, включая stable-ID replay. Смена pin между crypto и записью откатывает всю транзакцию. Потеря ответа COMMIT возвращает ошибку и нулевой Receipt, без автоматического resend. Caller должен сверить состояние по стабильным IDs до явного повтора.

`Context` содержит весь исходный admission Intent, включая exact template bytes, principal, request, stream/revision, target, дайджест и Guard policy, а также все поля `releaseauth.Expected`. Это **независимый** результат authenticated intake: его нельзя восстанавливать из только что прочитанного DB record или Statement. `SpecDigest` и соответствующая версия должны быть уже вычислены/проверены upstream codec; здесь нет алгоритма SecureWorkload canonicalization. Guard получает оригинальный Context снова и не принимает DB снимок за ожидание.

`Policies.Current` — внешняя, аутентифицированная и актуальная policy source. Она вызывается на каждом действии. DB возвращает только mirror, без key bytes; Go сравнивает его с внешним pin и проверяет подпись внешним Ed25519 key. Новый adapter не загружает signed trust bundle и не обеспечивает online отзыв самостоятельно. Authenticity/currentness внешней policy остаётся обязанностью composition provider. Сравнение store UUID не доказывает integrity или отсутствие одновременно работающих восстановленных копий.

<a id="sql-и-полномочия"></a>

### SQL и полномочия

`release_domains` регистрирует operator-only store/domain/spec policy на scope; `release_contexts` — только приложение Provenance Authorizer. Регистрация не создаётся автоматически из CR, envelope или пустой БД. `014` требует отсутствия admitted intents; существующие строки не получают новую квалификацию задним числом.

Старые raw Authorizer/intake implementations перенесены в owner-only helpers. ACL cleanup снимает также direct LOGIN и DEFAULT PRIVILEGES. Старый `record_admitted_guard` оставляет только typed Deny/NoOp: истечение авторизации не должно мешать честно сохранить отказ. Allow требует нового gateway. Проверка полного принятого контекста и текущего pin повторяется на SQL reserve/marker. Чтение Guard-проекции проверяет структуру, не захватывая заранее trust/key locks; финальный Allow сохраняет прежний binding → trust/key порядок.

SQL **не** проверяет Ed25519. Украденный Authorizer DB credential по-прежнему может записать ложное assertion; Go intake/Guard отвергают его после своей проверки bytes. Возможность вызвать новый SQL gateway напрямую не заменяет Go verification или будущий Executor PEP. Сохранённый Allow/Receipt не является AuthorizedCommand и не доказывает результат Kubernetes mutation.

Retained-object adoption (`expectedDeploymentUID`) этим профилем отвергается до транзакции: без отдельного binding-протокола оно не превращается в Create. ArtifactAuthorization/provenance, полноценный CR codec, signed policy loader, Executor PEP/dispatch, FW-03/FW-04 matching/selection остаются отдельной работой. Существующий глобальный SQL trust/worker fence не стал scoped аренда.

<a id="воспроизведение"></a>

### Воспроизведение

Нужны Python 3, Docker, cached обычные Debian `golang:latest` и `postgres:latest` и уже подготовленный module cache `/tmp/aprime-pg-modcache` с pinned root dependencies. Pull, module fetch, Alpine, существующая БД или кластер не используются.

```bash
python3 -I -B conformance/releaseadmission/check.py \
  --process-image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.222.0/24 --output /tmp/release-admission-new-run
python3 -I -B conformance/releaseadmission/mutate.py \
  --image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.223.0/24 --output /tmp/release-admission-new-mutants
```

Output должен отсутствовать. Subnet — выбранная оператором свободная private Docker /24; при конфликте runner отказывает, без fallback на host networking. Образы разрешаются в локальные image IDs до использования. Runner создаёт internal Docker network и один собственный PostgreSQL. Go executable запускает каждую роль отдельным non-root/read-only контейнером, с отдельным mTLS mount; release закрытый ключ остаётся в другом OpenSSL mount без сети.

`fixture/main.go` — только тестовый composition executable с generated config, не production parser. Подписи настоящие: Python независимо формирует DSSE PAE, OpenSSL подписывает, Go проверяет. Intake/spec/Plan/session/observation inputs синтетические; Kubernetes не запускается и deployment success не утверждается. Пакет сохраняет public requests/key и журналы; закрытый ключ, клиентские TLS credentials и binary удаляются вместе с disposable directory/контейнерами.

18 live scenarios охватывают три действия, replay, context substitution, поддельные DB assertions, purpose/scope ACLs, expiry с Deny/NoOp, key material у marker, изменение actual admitted template, три детерминированные verify→commit гонки и откат при сбое context journal. Barrier в тестовые данные останавливает **после настоящего crypto**, затем оператор меняет DB pin. Mutation runner требует именованный semantic failure: 7 Go и 2 SQL mutations; ошибка компиляции или установки не считается обнаружением. Общий исторический аудит этим runner не запускается.

<a id="первая-приёмка-secureworkload"></a>

### Первая приёмка SecureWorkload

Из корня проекта запустите локальный Kubernetes API и затем отдельный PostgreSQL 18.6. Первая команда выводит путь `Reports`. В переменной `gate` укажите его подкаталог `gate`. Вторая команда пишет результаты в stdout в формате JSONL и возвращает ненулевой код при расхождении с ожиданием.

```sh
sh conformance/gitopshealth/run-docker.sh
python3 -I -B conformance/releaseadmission/check-workload-intake.py --observations "$gate/intake-observations"
```

В envtest читатель с правом GET на `test-ns/release` сохраняет три ответа. Первый и второй имеют один UID и поколения 1 и 2. У пересозданного CR исходная спецификация и новый UID. Для каждого выпуска стенд подписывает DSSE ключом Ed25519. Издатель выпуска получает ожидаемые поля из тестового задания. Приёмка получает спецификацию из сохранённого ответа API. Обе стороны вычисляют SHA-256 компактного JSON с отсортированными ключами в учебном профиле `fixture/secureworkload-spec/v1`. Идентичность кластера задаётся в настройках опыта.

| Сценарий | Где наблюдать | Критерий |
|---|---|---|
| Две одновременные подачи одного выпуска | Два процесса Go и PostgreSQL | Оба вернули тот же ID. Одно намерение, одна запись CR и одно событие принятия. До планирования операций 0. |
| Один UID, два разрешённых поколения | Отдельный LOGIN планировщика и чтение приёмки | Два разных Operation ID. Для каждого читаются исходные UID, поколение, запрос, principal и SHA-256 конверта выпуска. |
| Пересозданный CR или изменённое поколение со старым выпуском | Go, повтор SQL под тем же LOGIN, счётчики БД | Отказ `23514`. Первая привязка и операция сохраняются. |
| Повтор поколения или идентификатора запроса домена при новой приёмке | PostgreSQL | `23505`, число намерений и записей CR сохраняется. При конфликте поколения прежняя операция остаётся `active`. |
| Попытка связать один UID с другим потоком или дописать его к ранее принятому намерению | PostgreSQL | `23514`. В конкурентном случае БД фиксирует ожидание блокировки обычной приёмки. После её COMMIT запись CR не появляется. |
| Границы полномочий | Раздельные соединения PostgreSQL | Другая область получает `23514` при чтении операции, издатель статуса получает `42501`. Выделенная приёмка получает `42501` на обычную функцию принятия. |

`Service.AdmitWorkload` повторно проверяет подпись и действующую политику. Миграция 036 сохраняет происхождение CR в транзакции принятия и различает principal выпуска, LOGIN и OID приёмки. `read_secureworkload_operation` возвращает результат после фиксации плана. Его `ReleaseEnvelopeDigest` относится к разрешению на выпуск. Для утверждения о результате Pod нужны собственная попытка этой операции, подписанный результат и квитанция его приёма. [Миграция 036](../../sql/operationstore/036_secureworkload_intake.sql) · [Контракт CR](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md)
<a id="попытка-принятой-операции"></a>

### Попытка принятой операции

Из корня проекта укажите в `gate` каталог полного запуска `sh conformance/gitopshealth/run-docker.sh`. Файлы `intake-observations/first.json` и `next.json` содержат ответы именованного GET для двух поколений одного CR. Выходной каталог должен быть новым. Штатная приёмка проверяет новый подписанный выпуск для каждого поколения.

```sh
python3 -I -B conformance/releaseadmission/check-workload-attempt.py --observations "$gate/intake-observations" --output "$gate/attempts"
```

| Проверка | Источник | Наблюдение |
|---|---|---|
| План, эффект и попытка для каждого поколения | Ответы функций планирования и работника, отдельный LOGIN приёмки | Экспорт 037 совпадает с сохранёнными идентификаторами операции, плана, эффекта и попытки. У двух поколений разные операции и попытки. |
| Повтор той же команды работника | Один Attempt ID и одна сессия до и после принятия второго поколения | Сначала возвращён тот же ID. После смены поколения операция получила `superseded`, повтор отклонён с `23514`. Исходная попытка сохранила `proposed` и `not_committed`, историческая связь читается. |
| Отсутствие выданной квитанции | Отдельный LOGIN чтения подписанта и подсчёт строк БД | Чтение 028 вернуло `23514`, квитанций для попытки 0. Перекрёстное чтение 037 по ревизиям вернуло `23514`, издатель статуса получил `42501`. |
| Подписанный отчёт другой операции | Штатный верификатор и архивная квитанция A с той же целью отображения | Архивный контроль прошёл историческую проверку. Новая попытка с этой квитанцией и новая попытка без файла квитанции вернули код 1 и пустой stdout. |

Стенд сохраняет экспорт БД и байты подписанного выпуска в подкаталогах `first` и `next`. Архивный положительный контроль использует сохранённую работу, SQL и выданную ранее подпись. Архив предшествует первой приёмке CR, поэтому UID и поколение для показа в этом контроле получены из локального опыта. Новые попытки в БД дошли до предложения работником. [Схема 037](../../sql/operationstore/037_secureworkload_attempt.sql) · [Условия регистрации](../podoutcomeverify/README.md#регистрация-по-попытке-operationstore)

<a id="удаление-cr-при-открытом-допуске"></a>

### Удаление CR при открытом допуске

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --output "$PWD/tmp/retain-check"
```

Команда требует Docker и новый каталог результатов. Имена, UID, версии API, идентификаторы операции и попытки назначаются заново. Положительный контроль издателя использует подписанное архивное свидетельство. Для опыта с работником стенд подписывает отдельный выпуск для спецификации того же CR и принимает его на PostgreSQL с миграциями 001–037. После подготовки зависимостей проверяется изоляция сетей двух исполняющихся стендов.

| Момент | Источник наблюдения | Проверяемый результат |
|---|---|---|
| До DELETE | GET администратора и SQL | На UID и первое поколение CR уже выданы план, эффект и сессия работника. Операция `active`, попыток 0, закрытий 0. |
| Получен `deletionTimestamp` | Второй GET того же CR и SQL при удерживаемом тестовом финализаторе | Спецификация и ранее опубликованный статус сохранены. Операция ещё `active`. Первая команда `propose_admitted_attempt` создаёт попытку, повтор возвращает тот же ID. |
| Явно закрыт допуск | Раздельные подключения ролей | Для `fixture_status` и `fixture_intake` отмена отклонена с `42501`. Обладающая правом отмены роль `fixture_legacy` переводит операцию в `cancelled`. Повтор старого предложения и запрос с новым ID и отдельной действительной сессией дают `23514 operation is not active deploy`. |
| Координатор классифицирует попытку | SQL на базе с установленным DispatchGate | До и после закрытия возвращено `23514 proposed cancellation requires qualified gate ledger mapping`. В таблице одна попытка `proposed`, статус отправки `not_committed`, время маркера NULL, эффект `not_checked`, записей завершения 0. Исторический экспорт 037 читается. |
| Завершение опыта | Независимые GET администратора | До снятия тестового финализатора CR совпадает со снимком при удалении. Затем GET даёт 404. У вновь созданного объекта с теми же именем и спецификацией другой UID и пустой статус. |

В `store.jsonl` записаны ответы БД, в `api/store-publication/capture/` лежат снимки и аудит запросов издателя, в `api/health.jsonl` — вывод проверок CLI Argo CD. Команда возвращает ненулевой код при расхождении с таблицей. Успешное завершение воспроизводит в том числе обнаруженный разрыв. Автоматическое закрытие допуска при DELETE остаётся открытой частью Retain. Для вывода о судьбе уже отправленного изменения потребуется наблюдение за целевым Deployment и квалифицированное сопоставление с журналом DispatchGate. [Жизненный цикл и Retain](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.ru.md) · [Предусловия классификации](../../sql/operationstore/012_attempt_sessions.sql)

<a id="закрытие-допуска-до-и-после-маркера"></a>

### Закрытие допуска до и после маркера

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage reserved --output "$PWD/tmp/retain-reserved"
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage marked --output "$PWD/tmp/retain-marked"
```

В каждом запуске администратор стенда заранее регистрирует свою область в схеме 037 и связанном DispatchGate. Публичные отпечатки конечная точка, ключа API и сертификата тестовой сессии берутся из этого экземпляра envtest. Ключ сессии остаётся внутри контейнера API. Идентичность кластера задана оператором фикстуры. У издателя исторической квитанции и новой попытки разные основания для проверки.

Клиент с правом GET на `test-ns/application` проверяет наличие Deployment. После ответа 404 стенд передаёт наблюдение в SQL. Guard через mTLS заново проверяет подпись выпуска. Работник вызывает штатный `reserve_admitted_dispatch`. Стенд сверяет результат с экспортом 037 по операции, плану и попытке, затем проверяет цель, эффект, решение Guard, сессию и отпечатки. Для `marked` отдельный LOGIN исполнителя фиксирует транзакцию `commit_admitted_dispatch` и читает состояние маркера. В обоих случаях Kubernetes удерживает CR после DELETE. Закрытие допуска инициирует отдельная роль приёмки.

| Когда пришёл DELETE | До явного закрытия | Запрос, ожидавший фиксации закрытия | Что осталось в БД |
|---|---|---|---|
| После резерва | Две таблицы содержат один ID команды. Повтор резерва возвращает ту же команду. Событий использования и маркеров 0. | Исполнитель попытался зафиксировать маркер. После ожидания получил `23514 operation is not active deploy`. | Операция `cancelled`, попытка `reserved / not_committed`. В каждом из двух бюджетов зарезервирована 1 единица, списано 0. Координатору для завершения попытки требуется квалифицированная связь с журналом Gate. |
| После маркера | В обоих журналах один и тот же ID маркера, событие `unused` и одно удержание. Исполнитель ещё читает согласованные данные этой попытки. | Чтение исполнителя после ожидания получило `23514 dispatch sent plan or Operation context rejected`. Повтор подтверждения маркера также отклонён. | Закрытие `cancelled` сохранено, операция `indeterminate`, попытка `executing / may_have_been_sent`. Оба бюджета учли по 1 единице. Маркер, `unused` и удержание сохранились. |

В `store.jsonl` строка `executor_waited_for_closure` связывает два PID, роли и событие ожидания по `pg_blocking_pids`. Стенд разрешает COMMIT отмены только после наблюдения этой блокировки. В `api/store-publication/capture/deployments.audit.jsonl` сохранены все завершённые запросы к Deployments и их подресурсам в тестовом пространство имён. Отдельный GET по другому имени дал 403. Три GET целевого имени дали 404 до DELETE, во время удаления и перед снятием тестового финализатора. Для каждого ответа проверяется, что время события API входит в интервал запроса клиента.

Удаление CR оставляет окно до явного закрытия допуска. В этих двух опытах у исполнителя были только SQL-вызовы. Отправке через Kubernetes посвящён опыт ниже. Для классификации эффекта в OperationStore требуется отдельное наблюдение. [Модель Retain](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.ru.md) · [Миграция связи с DispatchGate](../../sql/operationstore/015_executor_dispatch.sql) · [Измерения и границы опыта](../../docs/secureworkload-dispatch-2026-11-26.json)

<a id="удаление-после-выдачи-разрешения-в-postgresql"></a>

#### Удаление после выдачи разрешения в PostgreSQL

Профиль `authorized` моделирует остановку между подтверждённым COMMIT выдачи и первым запросом на изменение Deployment. Запуск создаёт частный Kubernetes API с etcd и отдельный PostgreSQL с миграциями по 037 включительно. Для нового опыта укажите свободное имя каталога.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage authorized --output "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/check-authorized-use.py "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/test-authorized-use.py "$PWD/tmp/retain-authorized"
```

| Момент | Где наблюдалось | Критерий |
|---|---|---|
| Перед выдачей и после неё | PostgreSQL и отдельные процессы с Go-адаптером `executorstore.Store.Recheck` | `fixture_executor` по mTLS получает квитанцию `consume_dispatch_use`. Другая сессия читает события `unused`, `use_authorized` с последовательными версиями. Go видит тот же ID вызова, команду, попытку и Guard. Повтор выдачи отклоняется с `PGA01`. |
| У CR появился `deletionTimestamp` | Именной GET Kubernetes, PostgreSQL, Go | Под тестовым финализатором исходный UID сохраняется. Закрытие в БД ещё отсутствует. SQL и Go читают исходный `invocationID`. |
| Явное закрытие | `pg_blocking_pids`, SQL и Go | Транзакция `fixture_legacy` удерживает блокировку. После её COMMIT ожидавшее чтение получает `23514`. Новый процесс Go подключается к БД и получает отказ на этапе `Recheck`. Квитанция, обе записи журнала и списания бюджетов сохраняются. |
| Запросы к Deployment на протяжении опыта | Аудит kube-apiserver и измерения именного читателя | GET другого имени даёт 403, три GET целевого имени дают 404. Запросов на изменение в этом пространство имён — 0. Состояние эффекта в БД — `not_checked`. |

Для получения квитанции стенд вызывает публичную SQL-функцию под зарегистрированной ролью. Штатный Go-адаптер участвует в последующих чтениях. Контейнеры во время измерения разделены. Отдельный компонентный контроль `TestOneExactCreateAndNoReplay` использует Go, журнал в памяти и локальный mTLS-сервер. [Первичные результаты](../../docs/secureworkload-authorized-2026-11-26.json)

<a id="отмена-после-установки-tls-исполнителем"></a>

#### Отмена после установки TLS исполнителем

Команда ниже создаёт частные PostgreSQL, kube-apiserver и etcd в одном сетевом пространстве Docker с `--network none`. Отдельный контейнер собирает испытательный клиент. Для локального кеша можно задать пути внутри проекта. `APRIME_GITOPS_APISERVER_FILE` и `APRIME_GITOPS_KUBECTL_FILE` принимают kube-apiserver и kubectl 1.37.3 для Linux/amd64, `APRIME_GITOPS_ETCD_ARCHIVE` — официальный архив etcd 3.7.4. Для кеша клиентского и серверного бинарников Kubernetes в одном архиве поддерживается `APRIME_GITOPS_ENVTEST_ARCHIVE`. Известные файлы версии 1.37.0 обновляются в сборочном контейнере. Контейнер сверяет SHA-256 каждой поставки. [Версии инструментов](../gitopshealth/prepare-tool.sh) Закрытые ключи и исполняемые файлы остаются внутри контейнеров.

```sh
python3 -I -B conformance/releaseadmission/check-inflight.py --output "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/check-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/test-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
```

В двух последовательных операциях одного намерения читатель получает байты шаблона из CR. Стенд сверяет их с отдельно подписанным разрешением. Исполнитель вызывает `Service.Execute` и фиксирует использование разрешения в PostgreSQL. В испытательной сборке наблюдатель делает паузу после TLS, непосредственно перед штатным чтением допуска в транспорте. В `cancel` отдельное соединение подтверждает COMMIT отмены до снятия паузы. В `deliver` допуск остаётся открытым. Обе операции обращаются к одному API с одним клиентским сертификатом.

| Сценарий | Клиент и БД | Аудит API и независимый GET |
|---|---|---|
| `cancel` | Исполнитель подтвердил использование, при последнем чтении его собственный серверный сеанс получил `23514`. | Между GET 404 и повторным GET 404 зарегистрировано 0 POST. |
| `deliver` и повтор | Последнее чтение вернуло тот же `invocationID`. Исполнитель получил 201. Повторное использование отклонено. | Один POST от сертификата исполнителя, затем GET 200 с тем же UID и спецификацией. |

`postgres-before.log` и `postgres-after.log` содержат строки одного PID. `dispatch.json` связывает его с mTLS-ролью PostgreSQL, ID операции, попыткой и моментами закрытия. `prewrite-read.json` сохраняет результат чтения в процессе Go. `deployments.audit.jsonl` охватывает завершённые запросы к Deployments тестового пространство имён. API версии 1.37 добавляет значения по умолчанию в `requestObject`. Офлайн-проверка сверяет все поля этого представления и спецификацию отдельного GET. Время SQL в журнале имеет точность до миллисекунд.

Отмену выполнила роль `fixture_legacy` после наблюдения `deletionTimestamp`. Реакция контроллера на DELETE проверяется ниже. Отмена уже после последнего чтения остаётся отдельной границей. [Результаты и границы опыта](../../docs/secureworkload-inflight-2026-11-26.json)

<a id="реакция-контроллера-на-удаление-cr"></a>

#### Реакция контроллера на удаление CR

Стенд запускает `secureworkload.Register` через менеджер controller-runtime. В отдельном процессе менеджер получает сертификат для именного GET, LIST/WATCH с фильтром `metadata.name=release` и обновления статуса. Его источник отображаемых данных получает снимок уже допущенной в PostgreSQL операции. Появление статуса `Accepted` с её идентификатором служит положительным контролем.

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --output "$PWD/tmp/watched-retain"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/watched-retain" --observations-only
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/watched-retain"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/watched-retain"
```

Роль стенда удаляет CR с предусловиями на UID и resourceVersion. Тестовый финализатор удерживает CR. После того как API отдаст контроллеру ревизию с `deletionTimestamp`, независимый клиент PostgreSQL не менее двух секунд читает ту же операцию. Затем первый процесс завершается. Второй запускается с пустым кешем и тем же клиентским сертификатом. После его GET начинается второе окно той же длительности. Период обновления проекции у обоих менеджеров равен одному часу.

Если после обоих окон допуск открыт, отдельная mTLS-сессия вызывает штатную функцию отмены как `fixture_legacy`. Это положительный контроль наблюдения за БД. Его время, PID и SQL сохранены отдельно. `controller.audit.jsonl` содержит события Kubernetes API, `store-samples.jsonl` — результаты запросов к первичной БД. Для каждого менеджера сохранены его PID, число обращений к источнику статуса и аудит GET той же удаляемой ревизии.

Команда с `--observations-only` возвращает 0 при согласованных первичных данных и контролях. Команда без флага дополнительно требует закрытия допуска при работающем первом менеджере в измеренном окне. Код 1 означает наблюдавшееся невыполнение этого критерия. Код 2 означает, что первичных данных для вывода недостаточно. Две секунды выбраны для локального опыта. Промышленный норматив времени реакции определяется отдельно.

У API 1.37.0 в опыте поколение при приёмке было 1, после DELETE при сохранённом финализаторе — 2. Спецификация и UID совпали. Проверка сопоставляет предыдущее поколение и resourceVersion с записью приёмки и предусловиями DELETE, а версию удаляемого объекта — с ответом самого API и последующими GET обоих процессов. [Окна наблюдения и результат проверки готовности](../../docs/secureworkload-watched-retain-2026-11-26.json)

<a id="автоматическое-закрытие-допуска-retain"></a>

#### Автоматическое закрытие допуска Retain

Команда `aprime-secureworkload-retain watch PROFILE.json` запускает отдельный процесс для одного ранее принятого SecureWorkload. Оператор заранее регистрирует LOGIN и его OID в таблице `pipeline_admission.secureworkload_retain_principals`, указывает идентификатор запечатанного плана и группу API. В профиле процесса задаются UUID хранилища и плана, кластер, пространство имён, имя, UID и первое поколение из квитанции приёмки. Для Kubernetes и PostgreSQL используются разные клиентские сертификаты и независимо заданные адреса, имена TLS, CA и SPKI. Схема профиля и его заполнение для стенда приведены в коде команды и функции `enroll_retainer`. [Команда](../../cmd/aprime-secureworkload-retain/main.go) · [Конфигурация стенда](check-watched-retain.py)

В Kubernetes учётной записи достаточно `get/list/watch` с `resourceNames` для одного CR. Событие инициирует свежее именованное чтение. Для обращения к SQL требуется сохранённый UID, поколение не ниже принятого и присутствующий `deletionTimestamp`. Миграция 038 сверяет полномочие текущего LOGIN, привязку исходной приёмки и текущую ревизию потока. Она сохраняет первую квитанцию в транзакции закрытия. PostgreSQL доверяет сообщению зарегистрированного читателя о содержимом GET. В эксперименте отдельный аудит API позволяет проверить это сообщение. [Миграция](../../sql/operationstore/038_secureworkload_retain.sql)

Для двух независимых опытов из корня проекта нужны Docker и Python. Каждый путь вывода должен быть новым.

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --with-retainer --output "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain.py --output "$PWD/tmp/retain-status-only"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py --observations-only "$PWD/tmp/retain-status-only"
```

В режиме с обработчиком сверяются владелец и время закрытия в БД, поколение и `resourceVersion` в первой квитанции, stdout обоих процессов и GET каждого из них. После перезапуска и четырёх параллельных повторов сохраняется одна квитанция. В режиме с одним издателем статуса после ручной отмены выполняется отдельный SQL-контроль `closed_elsewhere`. Его результаты находятся в `operator-replay/result.json`. Строгая проверка этого профиля возвращает 1 при открытом допуске в первом окне. Код 2 означает неполную или противоречивую запись опыта.

Испытание использует финализатор стенда, который удерживает CR для чтения. Для объекта, успевшего исчезнуть до GET, обработчик пропускает 404. Выбор владельца и момента снятия продуктового финализатора остаётся отдельной задачей. Здесь отслеживается закрытие допуска в OperationStore. Тестовый Attempt находится в `proposed/not_committed`. Опыт с исполнителем между TLS и POST описан отдельно. [Проверка исполнителя](check-inflight.py)

<a id="финализатор-retain-v2"></a>

### Финализатор Retain v2

Стенд запускает `aprime-secureworkload-retain watch PROFILE.json`, PostgreSQL, etcd и kube-apiserver на loopback в одноразовом Docker-контейнере с сетью `none`. Сборочный контейнер может обращаться к реестру модулей. Для повторного использования архива envtest задайте `APRIME_GITOPS_ENVTEST_ARCHIVE` равным пути к нему внутри проекта. Драйвер проверит SHA-256 архива. Для каждого опыта нужен новый подкаталог.

```sh
mkdir -p tmp
run=$(mktemp -d "$PWD/tmp/lifecycle-XXXXXX")
for scenario in baseline sole restart missing recreated marked bound; do
    python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case "$scenario" --output "$run/$scenario" || exit 1
done
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$run/restart"
python3 -I -B conformance/releaseadmission/test-lifecycle-evidence.py "$run"/*/
```

Сверка читает локальные журналы API, снимки первичной БД, квитанции процессов и принятый релиз. Код 0 означает, что записи согласуются со сценарием. Опция `--require-finalizer` возвращает 1 для измеренного пробела v1. Отсутствующие или противоречивые записи дают код 2. В сценарии `baseline` штатный драйвер выбирает сохранённый профиль v1. Для опубликованного сравнения бинарник v1 также собран из предыдущего дерева исходников.

Для v2 зарегистрируйте конкретный UID до первой приёмки CR. После выпуска плана закрепите LOGIN за этим планом. В профиле задайте `Version=aprime-secureworkload-retain/v2`, отдельные идентичности API и БД, пины CA/сертификата/ключа сервера и числовые адреса. Kubernetes-роль разрешает `get/list/watch/patch` для одного имени. Пример политики с `failurePolicy: Fail` привязан к группе `aprime.example.test`, объекту `test-ns/release` и имени аутентифицированного пользователя `aprime-lifecycle`. Для другого окружения значения задаёт его оператор. В двух dry-run запросах с правом PATCH API проверяет защиту spec и изменение служебного ключа другим пользователем. [Политика](../../k8s/argocd/lifecycle-finalizer/policy.yaml) · [Схема регистрации](../../sql/operationstore/README.md#039-финализатор-для-зарегистрированного-uid)

В `restart` стенд прерывает три реальных процесса и временно отзывает право PATCH. В `marked` используется подписанный профиль `aprime/deployment-template-bytes/v1` и точные байты `testdata/dispatch-create.json`, прочитанные из API. Контроль на тех же данных с верным хешем в чужом поле заканчивается `hold/blocked` и откатывается до запуска процесса. Рабочий путь получает подписанное разрешение Guard, до установки ключа получает SQLSTATE 23514, после его установки записывает маркер. В `bound` предыдущая ревизия того же потока оставляет действующую привязку к тому же ресурсу. Историческое наблюдение и запись о проверке подписи для этой привязки заданы фикстурой БД. Ограничения целостности включены. Проверяется сохранность существующей привязки при закрытии нового плана. Для оценки криптографии Witness, исполнения Deployment и выхода из неопределённого состояния нужны свои опыты. [Наблюдения](../../docs/security-local.md#финализатор-secureworkload)


<a id="проверки-восстановления-retain"></a>

#### Проверки восстановления Retain

Команда `python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --help` перечисляет доступные сценарии. В `replicas-pin` задержанное наблюдение второй реплики оставляет план в фазе `pinned`. В `replicas-release` стенд временно запрещает PATCH. При том же задержанном наблюдении план остаётся в `releasing` до разрешённого снятия финализатора и нового GET. Проверка сверяет версии в записи `retry`, оба удостоверения, аудит Kubernetes и единственную квитанцию закрытия. Для этих сценариев нужны Retain v2 из текущих исходников и миграция 040.

В штатных сценариях `pair` и `failover` поле `phase_evidence.pinned` связывает два завершённых именных GET с выборкой PostgreSQL `both_ready`. В этот момент операция ещё `active`, версия исходная, на объекте есть оба финализатора. Поле `phase_evidence.released` связывает выборку `recovered` с GET после закрытия, в том числе от перезапущенной реплики. У каждого GET указан `auditID` для сверки с `audit.jsonl`. Счётчики `closure_rows` и `retain_receipts` берутся из истории БД. Доступность приложения в этих опытах не измерялась.

На Linux потребуются Docker, Python 3.11 или новее и OpenSSL 3 для офлайн-проверки двух подписей. Запускайте из корня проекта. Каждый каталог сценария содержит результат, снимки первичной БД и аудит Kubernetes. Для повторного запуска создайте новый каталог.

```bash
out=$(mktemp -d "$PWD/tmp/retain-check.XXXXXXXX")
(
  set -e
  for scenario in pair failover retired witness-present witness-absent; do
    python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case "$scenario" --output "$out/$scenario"
  done
  python3 -I -B conformance/releaseadmission/test-lifecycle-evidence.py "$out"/{pair,failover,retired,witness-present,witness-absent}
)
```

В `pair` работают два процесса команды `watch` с разными клиентскими сертификатами Kubernetes и одним зарегистрированным логином БД. В `failover` один процесс штатно остановлен до запроса удаления. В обоих случаях первая реплика запускается заново. Число записей закрытия и квитанций для плана находится в `closure-history.json`, версии операции — в `primary.jsonl`, список финализаторов после перезапуска — в `final.json`. Проверяющая программа связывает эти события с одним UID и учитывает сертификат каждого участника аудита.

В `retired` исходная привязка другой операции задана фикстурой. Её завершает роль владельца таблицы в одноразовой БД. В `owner-change.json` записаны роль, идентификатор и версия изменённой привязки. Этот опыт проверяет реакцию Retain на подтверждённое изменение в БД.

В `witness-present` и `witness-absent` исполнитель один раз отправляет запрос создания Deployment с нулём реплик. После закрытия допуска независимый Witness читает именованный объект и подписывает ответ. Проверяющий процесс получает свой сертификат БД и публичный доверенный ключ. В `current-observation.json` сохранены точные байты ответа и подписанное наблюдение, в `observation-match.json` — оценка текущего состояния. Офлайн-проверка сверяет подписи оператора и Witness, время, идентификаторы плана и запроса, ответ API и квитанцию исполнителя. Копии журналов с пропуском или изменением доказательства должны получить отказ.

Один сохранённый опыт можно проверить локально без Kubernetes или PostgreSQL.

```bash
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$out/pair"
```

[Измерения и границы выводов](../../docs/security-local.md#две-реплики-retain)

<a id="запросы-приложения-во-время-восстановления"></a>

#### Запросы приложения во время восстановления

В `pair` и `failover` опция `--application-control` запускает один HTTP-сервис на loopback внутри одноразового стенда. Для каждого из трёх окон клиент заранее планирует три GET на один URL. Нужны ожидаемый HTTP-статус, SHA-256 тела ответа и завершение в пределах заданного времени. Прикладной клиент и HTTP-сервис ведут отдельные журналы.

| Окно | Начало включительно | Конец исключительно |
|---|---|---|
| `before` | За `side_window_ms` до получения DELETE на зарегистрированный UID | Получение DELETE в аудите API |
| `during` | Получение DELETE | Наблюдатель прочёл первую полную строку `released` вернувшейся реплики для данного плана и операции |
| `after` | Получение этой строки | Через `side_window_ms` после неё |

В измерении учитывается запрос, у которого начало и конец укладываются в одно запланированное окно с учётом заданной погрешности часов. В режиме `healthy` ожидаются девять подходящих ответов. В режимах `one-503`, `one-wrong-body` и `one-timeout` второй запрос окна `during` получает соответственно HTTP 503, HTTP 200 с другим телом или клиентский тайм-аут. При тайм-ауте обработчик сервера отдельно фиксирует получение GET и отмену запроса. Следующий запрос идёт на тот же адрес.

```sh
out=$(mktemp -d "$PWD/tmp/retain-http.XXXXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case pair --application-control healthy --output "$out/run"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/run"
python3 -I -B conformance/releaseadmission/test-application-availability.py
```

Успех стенда означает, что он увидел ожидаемое поведение контроля. Офлайн-команда отдельно оценивает результат для клиента.

| Код | Смысл результата офлайн-команды |
|---|---|
| 0 | Все запланированные запросы подтверждены и удовлетворяют условиям. |
| 1 | Покрытие полное. Есть измеренные отказы. Причины и полученные статусы указаны по окнам. |
| 2 | Для неполного покрытия доля в соответствующем окне равна `null`. Приведены числа пропущенных запросов и записей с неопределённым окном. Архив без прикладного измерения получает `not_measured`. При противоречивом входе причина выводится в stderr. |

Для опыта на развёрнутом приложении сохраните в одном каталоге следующие данные. Офлайн-команда читает файлы локально и сверяет URL каждого GET с планом измерения.

| Вход | Источник и обязательные поля |
|---|---|
| `retain-enrollment.json`, `work.json` | Независимая регистрация `registration` и экспорт `Operation` с `StoreID`. Должны совпасть хранилище, план и `Target`. |
| `audit.jsonl` | Аудит Kubernetes. Нужна одна завершённая запись успешного DELETE с именем и группой из регистрации, временными метками и `auditID`. UID подтверждает возвращённый удаляемый объект. Для ответа `Status/Success` требуется UID в предусловии запроса. |
| `processes.json`, `restart-stdout.json`, `restarted.jsonl` | Интервал жизни экземпляра с `phase=restarted`, его PID, время чтения первой строки и SHA-256 её точных байтов с переводом строки. Для продолжающего работу экземпляра вместо времени выхода `stopped_at` укажите время последнего подтверждения его работы в `last_seen_running_at`. Для совпадающих PID в разных Pod укажите `pod_uid` процесса и наблюдения stdout. |
| `application-plan.json` | До первого запроса зафиксируйте `version=1`, уникальный `run_id`, `plan_id`, `uid`, время `planned_at`, один URL в `url`, ожидаемый 2xx в `expected_status`, `body_sha256`, положительные `requests_per_window`, `side_window_ms` и `deadline_ms`. В `clock_uncertainty_ms` укажите верхнюю границу расхождения часов клиента с обоими источниками меток. Значение `null` оставляет принадлежность запросов к окнам неопределённой. |
| `application-requests.jsonl` | Для каждой попытки клиент сохраняет `run_id`, `window`, номер `slot` от 1 внутри окна, `method=GET`, фактический `url`, `started_at` и `finished_at`. Для HTTP-ответа добавляются `status` и `body_sha256`. Для завершившейся без полного ответа попытки указывается `error=timeout` или `error=transport_error`. |

Время записывается в RFC 3339 с часовым поясом, отпечаток тела — в виде `sha256:` и 64 строчных шестнадцатеричных цифр. Учебный стенд дополнительно сохраняет журнал обработчика в `application-server.json`. По нему проверяются идентификаторы запросов, путь и наблюдения сервера. Доля успеха относится к заявленным GET в каждом окне. Для оценки непрерывной доступности или поведения под эксплуатационной нагрузкой нужен соответствующий профиль трафика на целевом стенде.

Четыре контрольных прогона сохранены в отдельном пакете. В нём есть журналы клиента, сервиса и источников меток UTC. SHA-256 архива — `011a823d8153be345bc811abcac29b301e48e92ace290e06359d83f52716beff`. Тесты сверяют контрольные суммы и повторно вычисляют результат для каждого прогона. [Архив наблюдений](testdata/retain-application-2026-12-04.zip) · [Таблица результатов](../../docs/security-local.md#прикладные-get-во-время-восстановления-retain)

```sh
out=$(mktemp -d "$PWD/tmp/retain-http-replay.XXXXXXXX")
python3 -I -B -m zipfile -e conformance/releaseadmission/testdata/retain-application-2026-12-04.zip "$out"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/captures/pair-healthy"
```

<a id="соединения-retain-с-postgresql"></a>

#### Соединения Retain с PostgreSQL

В сценариях `pair` и `failover` PostgreSQL 18 сохраняет этапы проверки клиентского сертификата, авторизации, готовности backend и отключения. Журнал `postgres-sessions.log` содержит исходные события двух работников между серверными метками одного плана. Оба используют логин `fixture_retain`. События группируются по идентификатору сессии PostgreSQL. У каждой реплики свой сертификат Kubernetes, поэтому её запросы можно отдельно проверить по аудиту API.

Изменение числа вызовов `pipeline_api.manage_secureworkload_finalizer` между двумя чтениями `pg_stat_user_functions` должно совпасть с числом завершённых SQL Execute. Снимки в `postgres-function-calls.json` связывают показания с первичной БД, планом и временем опыта. Parse и Bind учитываются при проверке целостности журнала. Процентили продолжительности Execute и подготовки соединения рассчитываются отдельно по методу ближайшего ранга и приводятся в микросекундах. Частота сессий использует длительность окна между метками, включая ожидания стенда. [Журнал соединений PostgreSQL](https://www.postgresql.org/docs/18/runtime-config-logging.html#GUC-LOG-CONNECTIONS) · [Статистика вызовов функций](https://www.postgresql.org/docs/18/monitoring-stats.html#MONITORING-PG-STAT-USER-FUNCTIONS-VIEW)

```sh
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-sessions "$out/pair"
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip
python3 -I -B conformance/releaseadmission/test-retain-sessions.py
```

Проверка с `--require-sessions` возвращает код 2 при отсутствии измерений или расхождении наблюдений. Прежние архивы по-прежнему доступны для пересчёта времени восстановления. [Результаты опытов](../../docs/security-local.md#соединения-retain-с-postgresql)

<a id="нагрузка-на-несколько-объектов-retain"></a>

#### Нагрузка на несколько объектов Retain

При пересчёте отчёта проверяются решения каждой реплики в порядке записи в её stdout. Реплика должна подтвердить `pinned` для своего плана до начала освобождения. Повторные подтверждения `released` допустимы. Возврат к более ранней фазе, несовместимые действие и фаза или иное решение после первого `released` дают код 2.

В каждом опыте работает один kube-apiserver с etcd и одна PostgreSQL. Для каждого зарегистрированного UID и плана запускаются две реплики. У каждой реплики свой сертификат API. Пара использует отдельную роль БД, привязанную к одному плану. Для второго имени стенд создаёт в своём API копию политики допуска с явным именем объекта и отдельным ValidatingAdmissionPolicyBinding. Перед нагрузкой проверяются запрет изменения финализатора посторонним пользователем и отказ в чтении соседнего имени для каждой реплики.

На Linux с Docker из корня проекта укажите новый каталог под `tmp/`. Оба опыта используют одну версию исходников. Переменная `APRIME_GITOPS_ENVTEST_ARCHIVE` позволяет передать существующий архив envtest внутри проекта. Сборщик сверяет его SHA-256. Исполняемые файлы стенда передаются между контейнерами.

```sh
out=$(mktemp -d "$PWD/tmp/retain-queue-XXXXXX")
python3 -I -B conformance/releaseadmission/check-retain-queue.py --objects 1 --output "$out/one"
python3 -I -B conformance/releaseadmission/check-retain-queue.py --objects 2 --output "$out/two"
python3 -I -B conformance/releaseadmission/retain_queue_evidence.py "$out/two/evidence.json"
python3 -I -B conformance/releaseadmission/test-retain-queue.py
```

Каждый объект получает восемь последовательных изменений аннотации и запрос DELETE с исходным UID и актуальным resourceVersion. Проверка сопоставляет ответы API, stdout каждой реплики, гистограммы её очереди, строки Execute PostgreSQL и счётчик функции финализатора. Публичный `evidence.json` содержит исходные измерения. `result.json` содержит рассчитанные средние. [Таблица результатов и границы измерения](../../docs/security-local.md#очередь-retain-и-общая-база)

<a id="расчёт-времени-по-сохранённым-журналам"></a>

#### Расчёт времени по сохранённым журналам

Из корня проекта команда читает ZIP на месте, сверяет контрольные суммы и проверяет каждый план по журналам API, БД и процессов. В JSON перечислены UID, план, идентификаторы двух событий аудита, исходные метки времени, длительности в микросекундах и диапазоны по сценариям.

Первый архив содержит пять прогонов и имеет SHA-256 `d3394c35fa4f528110601e2f5e0d04ddee34358370bf74d75e22332cb7e46d1b`. Во втором архиве стенд также отмечает время получения строки `released` от вернувшейся реплики. В каждом архиве `sources.json` указывает происхождение прогонов.

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-times-2026-11-27.zip
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip
python3 -I -B conformance/releaseadmission/test-retain-times.py -v
```

Тот же расчёт применим к двум собственным завершённым прогонам из предыдущего раздела.

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py "$out/pair" "$out/failover"
```

Для метрики возврата нужен первый завершённый GET того же итогового объекта от вернувшегося процесса. Аудит связывается с сертификатом и временем жизни процесса. Повтор одного UID и плана, противоречивый журнал или отсутствие такого ответа к замеру `recovered` дают код 2. [Значения для пяти прогонов](../../docs/secureworkload-retain-times-2026-11-27.json)

В новых прогонах `pair` и `failover` наблюдатель читает stdout вернувшегося процесса. При получении первого перевода строки он записывает время UTC. В `restart-stdout.json` сохраняются этот момент, PID и SHA-256 первой строки вместе с переводом строки. Проверка сверяет байты с `restarted.jsonl`, решение `released` с планом и операцией, а время с именным запросом к API и последующим замером первичной БД. Для прогона с `timed_restart_stdout=true` отсутствие записи даёт код 2. При совместном расчёте по обоим архивам поле `timed_restart_count` показывает, в скольких прогонах время получения измерено непосредственно. [Интервалы с измерением stdout](../../docs/secureworkload-retain-stdout-2026-11-27.json)
