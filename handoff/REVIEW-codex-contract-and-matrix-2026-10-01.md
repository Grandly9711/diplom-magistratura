# Ревью матрицы и черновика контракта A′

Дата: 01.10.2026. Проверяющий: Codex. Базовая ревизия: `f43938b152eeee30f3c2e3e7fea0194370a0a2dd`. Перед проверкой рабочее дерево чистое, `main` опережает локальную `origin/main` на два коммита.

Область: полный файл `docs/AS-IS-TARGET-MATRIX-2026-09-29.md` из `f43938b` и существующий `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md`. Авторский текст, ADR и код не изменялись. Этот файл содержит результаты ревью и предложения, а не принятые архитектурные решения.

Основание: `AGENTS.md`, `handoff/START-HERE.md`, `AGENT-CONTEXT.md`, `ADR.md`, оба ADR от 29.09, таблица инвариантов `handoff/README.md`, ворота P01–P09, skills `implement-a-prime` и `review-a-prime`.

## Результат для матрицы

Матрица пригодна как инвентаризация расхождений старого плана с принятыми требованиями. Существенных расхождений в рассмотренных темах не обнаружено. PostgreSQL, Argo/CRD, масштабирование, DSSE и обязательный обученный Advisor обозначены как TARGET; широкие legacy-команды не выданы за доверенный деплой. Неопределённость Tor publication оставлена открытой.

Повторены поиски хранилища, TTL и компонентов A′ из таблицы: каждый завершился с exit 1 без совпадений. Поиски legacy deploy, ограниченных fault/delete и `update-context` завершились с exit 0 с ожидаемыми совпадениями; `update-context` найден только в трёх тестовых запретах. Дополнительно прочитаны `validateLiveKubernetesTarget`, live preflight, `pinKubernetesContext`, `verifyKubernetesClusterBinding`, deploy wrapper и очистка scanner Pod.

Неблокирующая неточность ссылки: в строке 18 матрицы проверка наличия контейнера отнесена к `integration.go:271–280`, тогда как сама проверка находится в `internal/integration/integration.go:287–289`. Поведение описано верно; автор может уточнить ссылку.

Отсутствие совпадений относится к названным исходникам и строкам поиска. Оно не доказывает отсутствие любой возможной реализации вне этой области или свойства живого Kubernetes.

## Замечания к черновику SecureWorkload

`confirmed` ниже означает подтверждённый пробел или противоречие текста контракта. Нового CRD/controller/Authorizer/SQL runtime в дереве нет; эксплуатация и перечисленные будущие negative tests не воспроизводились.

### SW01 — неполная привязка release authorization к CR

SW01 | P1 | confirmed — пробел контракта | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:90@f43938b` | другой CR UID/generation при прежних подписанных полях | P08 требует сверки UID/generation → в обязательном предикате их нет | P02/P08, I10/I13 | статическое сравнение строк 76/90/94 с `POTENTIAL-BUGS-AND-GATES.md:66`; runtime test: not run | определить подписанную либо отдельно доверенно авторизованную привязку к UID/generation и порядок её получения.

`IntentKey` содержит CR UID и generation, но Authorizer в §5 сравнивает только перечисленные поля предиката. §4 допускает новый Operation при recreate и предлагает перенос binding после Retain. Поэтому нельзя считать дедупликацию или совпадение target самостоятельным выполнением P08. Глобальный запрет повторного использования request ID для другого CR также не определён.

Нужно описать, откуда берётся доверенная привязка к созданному API-server UID, как она сохраняется в accepted intent и перепроверяется перед dispatch. Простого добавления UID в Git-манифест недостаточно: до первого Create CR этот UID ещё не известен. Альтернативный протокол привязки должен быть явно рассмотрен ведущим.

Будущая проверка: авторизовать CR U1/G1, предъявить тот же release payload для U2/G1 и U1/G2; новый dispatch запрещён без соответствующей авторизации. Повтор события U1/G1 возвращает прежний Operation.

### SW02 — не определён барьер между finalizer и dispatch

SW02 | P1 | plausible—needs test | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:100@f43938b` | принять Operation, prune CR до patch finalizer, затем обработать очередь | Retain прекращает управление → реакция на неуспешную установку finalizer и допуск очереди не заданы | P04, I12/I14/I19 | межсистемная трасса §4/§6/§7; envtest: not run | сделать успешное закрепление lifecycle обязательным условием допуска к dispatch и описать остановку pending work.

В тексте finalizer устанавливается после появления Operation. Не сказано, остаётся ли этот Operation недоступным Executor до успешного patch по текущему CR UID/resourceVersion, и что происходит при NotFound, конфликте или уже установленном deletionTimestamp. Это гипотеза о возможной реализации, а не найденная ошибка работающего контроллера.

Будущие проверки: остановить Controller после принятия intent, удалить CR до установки finalizer, возобновить worker — dispatch отсутствует. Отдельно удалить CR после установки finalizer при queued Attempt и после `may_have_been_sent`; в последнем случае сначала классифицировать неопределённость. Уже отправленный запрос не считается отменённым задним числом. Протокол должен определить гонку cancellation/dispatch в store, не обещая Kubernetes fencing.

### SW03 — не определён случай изменения только authorizationRef

SW03 | P2 | confirmed — неполная таблица переходов | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:41@f43938b` | заменить только authorizationRef при том же clientRequestID | определить приём/отказ и связь с прежним Operation → specDigest прежний, generation новая, ни одно правило §4 этот случай явно не закрывает | I10/I13, P03/P07/P08 | сопоставление строк 33/41/76/78–81; runtime test: not run | выбрать семантику обновления ссылки и полный набор переходов.

Поле request ID объявлено меняющимся при каждом изменении spec, но исключённая из digest ссылка всё равно является частью spec. Нужно явно решить: такой update отвергается, требует нового запроса либо обновляет доказательство без нового Effect. Для допустимого обновления определить перепроверку текущего trust epoch и запрет возобновления уже отозванного разрешения.

Будущая проверка: поменять только ссылку на авторизацию; получить однозначно выбранный результат и отсутствие повторного dispatch. Отдельно проверить ту же ссылку с другим payload digest, неверной подписью и отозванным ключом.

### SW04 — эскиз scope не задаёт целостность ControlDomain

SW04 | P2 | confirmed — пробел эскиза | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:126@f43938b` | перенести эскиз placements в новую миграцию | уникальность Placement внутри ControlDomain → UNIQUE ссылается на отсутствующий столбец, связь с доменом scope не определена | I24, ADR-G:18 | чтение строк 120–135; PostgreSQL: not run | согласовать доменные ключи, FK и имена до реализации миграции.

В `placements` нет `control_domain_id`, хотя он использован в UNIQUE. Таблица scope объявляет `holder_worker_id`, а протокол использует `holder`. Это обозначенный автором эскиз, поэтому вывод не является ошибкой существующей миграции. В новой схеме нужны явные ключи и ограничения, запрещающие Placement ссылаться на scope другого ControlDomain; renewal и проверки переходов должны использовать одинаковые поля и полную политику истечения lease.

Будущие проверки: два конкурентных claim дают одного владельца; устаревшие epoch/version и истёкший lease отвергаются; Placement другого ControlDomain не связывается с этим scope. Crash после dispatch marker не разрешает blind redispatch.

## Наблюдённые проверки legacy baseline

Среда: Linux/amd64, `go version go1.26.8-X:nodwarf5 linux/amd64`. Кэш Go: `/tmp/diplom-go-cache`. Все команды ниже выполнены в этой сессии на базовой ревизии; exit 0.

| Команда | Результат |
|---|---|
| `GOCACHE=/tmp/diplom-go-cache go build -buildvcs=false ./...` | exit 0 |
| `GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -count=1 ./...` | exit 0; все пакеты с тестами прошли |
| `GOCACHE=/tmp/diplom-go-cache go vet -buildvcs=false ./...` | exit 0 |
| `gofmt -l .` | exit 0; вывод пуст |
| `bash scripts/test-minikube-context-isolation.sh` | exit 0; fake commands only |
| `bash scripts/test-check-pipeline-context-isolation.sh` | exit 0; fake commands only |
| `bash scripts/test-check-pipeline-live-target.sh` | exit 0; fake pipeline-tool only |

Синтаксис каждого shell-файла проверен отдельно, exit 0:

```sh
for script in minikube.sh scripts/*.sh
do
  bash -n "$script" || exit "$?"
done
```

`bash -n minikube.sh scripts/*.sh` также дал exit 0, но проверяет только первый файл: остальные передаются как его аргументы. Поэтому этот вызов не используется как свидетельство проверки всего `scripts/`.

Исторические before/after логи содержат красный `TestCollectKubernetesResilienceRepeatsPreflightBeforeEachFault` и последующий зелёный прогон. Это прочитанное свидетельство прежней сессии; красное состояние в этом ревью не восстанавливалось.

Живой Kubernetes, реальные Helm/Skaffold/Argo, envtest, PostgreSQL, KMS и DSSE не запускались. Зелёный legacy baseline подтверждён; доверенные свойства A′ и исправление SW01–SW04 остаются open.

## Следующий срез и владелец

Автору черновика (Claude указан в заголовке), с независимым ревью ведущего Codex/Astra: сначала уточнить SW01–SW04 и предложения K1–K6 в контракте, сохранив TARGET-статус. Проверяющий не редактировал авторский срез и не отправлял сообщения внешним агентам.

До CRD-кода необходимы решения о шаблоне и его allowlist, праве и протоколе переноса binding, release authority и хранении её доказательства, lifecycle/finalizer, Placement/scope и API group. Рекомендуемый первый профиль для обсуждения: CR в namespace цели, ограниченный Create и update образа одного контейнера, Retain, один Placement на scope. Это предложения, не новые принятые ADR.

После согласования этих решений — версионированная CRD/schema и минимальный scope/epoch/CAS с воспроизводимыми negative/concurrency tests. Новая SQL-база создаётся как новая реконструкция; ни этот отчёт, ни прежние SQL-логи не доказывают её готовность.
