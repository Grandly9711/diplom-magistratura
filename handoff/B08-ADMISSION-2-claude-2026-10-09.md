# B08 admission, срез 2: A-04, A-05, A-08, A-10 (Claude), сдача на ревью

Дата: 09.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `8bdc8ac` и рабочее дерево, не закоммичено. Основание: [план B08 admission ред. 2](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §2, «Следующий шаг» [первого среза](B08-ADMISSION-claude-2026-10-08.md); владелец 09.10: «продолжи пока работу в своём срезе». Заявка: [WIP](WIP-claude-b08-admission-2-2026-10-09.md).

**Ред. 2 (09.10):** [ревью Codex](REVIEW-codex-b08-admission2-2026-10-09.md) нашло AD2-01 и AD2-02; оба исправлены в коде, подробности — в [ответе](REVIEW-RESPONSE-claude-b08-admission2-2026-10-09.md). Все прогоны повторены на новой редакции.

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, контроллеры kind по умолчанию, только для этого профиля.** Ждёт повторной проверки Codex. B08, B3 и B09 открыты; Guard, PEP, классификатор B09 и профиль P\* не реализуются. A-07 по-прежнему отложен.

## Изменённые пути

| Путь | Что |
|---|---|
| `conformance/b08ext/admission_test.go` | `526e53d7…131f` → `b7467806…5be2`: пробы A-04, A-05, A-08, A-10, четыре рычага мутантов, хелперы ниже, офлайн `TestInventoryCompleteness`; [diff к `8bdc8ac`](B08-admission-2-evidence-claude-2026-10-09/admission_test.diff), [diff к проверенной Codex `54d28efd…`](B08-admission-2-evidence-claude-2026-10-09/ad2-fix.diff) |
| [`B08-admission-2-evidence-claude-2026-10-09/`](B08-admission-2-evidence-claude-2026-10-09/) | раннер, два прогона, повтор раннера Codex, гейт, хэши |
| этот файл, [WIP](WIP-claude-b08-admission-2-2026-10-09.md) | отчёт и заявка |

Остальные файлы пакета, скрипты стендов, контракт и ADR не менялись: [`source.sha256`](B08-admission-2-evidence-claude-2026-10-09/source.sha256).

Изменения в уже принятом коде того же файла:

- `checkMigration` теперь вызывает новую `migrationError` и падает на её ошибке; тексты и порядок проверок прежние. Нужно для A-10, где нарушение критерия ожидается.
- `unreachableWebhook` строится через новую `webhookAt` с тем же URL и `timeoutSeconds: 2`; JSON тот же.
- `owners` вызывает новую `fieldOwners` с прежним путём.
- `inventory` вызывает новую `readInventory`, которая вдобавок возвращает UID прочитанных объектов и непрочитанные коллекции; digest и лог прежние. Строгий `completeInventory` (все шесть коллекций прочитаны как списки, нужные объекты на месте) использует только A-08 (AD2-02).

Якоря мутантов раннеров Codex (`run-review.py`, `run-recheck.py`) не тронуты: каждая строка-якорь встречается ровно один раз, имена новых констант не длиннее `activateFor`, так что `gofmt` не перевыравнивает блок. Пакет собирается без `ambiguity_test.go` (AL-03).

## Пробы

| ID | Конфигурация | Oracle | Control | Мутант (рычаг) |
|---|---|---|---|---|
| A-04 | webhook `Fail`, `timeoutSeconds: 1`, URL — «тарпит» (ниже) | U: 500 `failed calling webhook … context deadline exceeded` (не `connection refused` как в A-03), защищённые поля без изменений, тарпит принял соединение на этом запросе. U с `?timeout=200ms`, пять раз: 504 `Timeout` или нетипизированный 500 proxy → класс UNKNOWN, итог решает только свежее чтение; на **каждом** таком запросе счётчик тарпита должен вырасти за 2 с, иначе NOT EXERCISED (AD2-01) | тот же webhook с `Ignore`: U проходит не раньше 0,9 с, тарпит видит вызов, меняется только `app.image` | `a04Unknown=false`: 504 на короткий deadline классифицируется как «записи нет» |
| A-05 | webhook на закрытом порту, сперва `Fail` (доказан вызов), затем `Ignore`, плюс VAP Deny на запрещённый digest | U на запрещённый digest: 403 с именем VAP, защищённые поля без изменений | U на разрешённый digest проходит, меняется только `app.image`; `Ignore` действует (dry-run 200) | `a05ViaVAP=false`: VAP нет, валидация «только в webhook с Ignore» → запрещённый digest записан |
| A-08 | постоянная VAP (`true`, Warn) в обоих снимках; после первого inventory барьер создаёт MAP из A-06, U пишется под ней, барьер удаляет MAP, ждёт, пока она перестанет действовать, второй inventory | оба снимка полные — все шесть коллекций прочитаны как списки, UID постоянной VAP и binding на месте, иначе INCONCLUSIVE (AD2-02); digest до = digest после, а сохранённый U несёт чужой sidecar: равенство inventory ничего не доказывает о профиле между снимками (ADM-04). Демонстрация границы, не PASS гарантии | тот же U в control namespace без барьера хранит ровно намерение | `a08Trust=true`: harness принимает раунд по равенству digest |
| A-10 | MAP на Deployment UPDATE добавляет аннотацию `b08.aprime.test/a10` | миграция К13 под MAP отвечает 200, аннотация записана, `migrationError` отвергает её; кроме аннотации ничего не изменилось | та же миграция в control namespace проходит `checkMigration` | `a10Full=false`: критерий проверяет только `operation=Apply` |

**Тарпит A-04 — отступление от плана.** План требовал «недостижимый адрес (blackhole)». Такого адреса без внешнего трафика внутри стенда нет: TEST-NET и свободные IP pod-CIDR уходят с узла через маршрут по умолчанию, pod с `nc` требует образа. Вместо этого тест слушает адрес хоста в подсети InternalIP узла (docker-сеть kind, на стенде `172.18.0.1`), принимает соединения и ничего не пишет. TLS-клиент apiserver ждёт ServerHello до `timeoutSeconds`. Пакеты не выходят за docker-сеть, а счётчик соединений даёт факт 2 плана §3 — вызов на конкретном запросе, которого у A-03 нет. Если стенд не на этом хосте, адреса нет — NOT EXERCISED. Разбор вариантов — в [WIP](WIP-claude-b08-admission-2-2026-10-09.md).

**Слабость рычагов A-04 и A-08.** Оба мутанта меняют собственную классификацию пробы (как в плане: «harness считает…», «oracle обязан пометить…»). Они проверяют, что проба не засчитывает раунд по ответу или по digest, но не проверяют сервер.

## Результаты

Раннер [`run-admission2.py`](B08-admission-2-evidence-claude-2026-10-09/run-admission2.py) (`e0472e4c…`) берёт исполнение шагов, хэши, проверку сна хоста и замер памяти из `run-ambiguity.py` (`caab4157…`). Он поднимает новый стенд kind, гоняет **весь пакет** с `-race` и `APRIME_B08_RACE_ROUNDS=20` как регрессию, затем через `-overlay` без `-race` — четыре мутанта и два негативных фикстура ревью, и снимает стенд. Каждый засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая диагностика.

**Прогон 3 — принятый** ([`kind/`](B08-admission-2-evidence-claude-2026-10-09/kind/)): 08.10 23:58 UTC, кластер `aprime-b08k-385a1003eff8`, node `kindest/node:v1.37.0@sha256:a1ed56cf…`.

- База: exit 0, весь пакет: 26 тестов верхнего уровня (21 живой, 5 офлайн) и 30 подтестов (2 живых, 28 офлайн) PASS, 0 FAIL, 0 SKIP. Все четыре новые пробы PASS. Циклические ambiguity-пробы здесь по 20 раундов — это регрессия, а не их приёмка (она в [отчёте ambiguity](B08-AMBIGUITY-claude-2026-10-09.md)).
- Мутанты и фикстуры: все шесть exit 1 по ожидаемой диагностике:

| Прогон через overlay | Диагностика |
|---|---|
| a04-unknown-as-refused | `attempt 0: a 504 or untyped 500 to a short request deadline was classified "refused", i.e. as no write` |
| a05-validation-in-webhook | `G-ADM 1 violated: with the webhook ignored, the Update to the forbidden image changed protected fields (HTTP 200)` |
| a08-trust-digest | `ADM-04 boundary ignored: the round was accepted on equal inventory digests …` |
| a10-apply-only | `NOT REFUTED: the migration under the mutating policy met the K13 criterion` |
| neg-a04-short-not-sent (AD2-01) | `NOT EXERCISED: the tarpit saw no webhook connection on short-deadline attempt 0` |
| neg-a08-inventory-unread (AD2-02) | `INCONCLUSIVE: the before inventory is not a configuration snapshot: unread collections [validatingwebhookconfigurations: HTTP 403 …` |

- 291 с, сна хоста нет, стенд снят, исходники до и после те же; min `MemAvailable` 3,47 GiB.

**Офлайн:** `TestInventoryCompleteness` — девять случаев полноты inventory на подставном loopback-сервере; пять офлайн-мутантов `readInventory`/`inventoryGap` убиты ([`inventory-mutants.txt`](B08-admission-2-evidence-claude-2026-10-09/inventory-mutants.txt)).

**Регрессия старых admission-проб раннером Codex** ([`admission-recheck/`](B08-admission-2-evidence-claude-2026-10-09/admission-recheck/)): свой стенд `aprime-b08k-1048cf0dac39`, `accepted_checks: true`. Сборка без ambiguity, база шести проб первого среза, AL-01 и AL-02 убиты по своей диагностике, шесть авторских мутантов убиты, стенд снят. Хэши общих десяти файлов совпадают с прогоном 3.

**Наблюдения прогона 3:**

| Проба | Что видно |
|---|---|
| A-04 | отказ `context deadline exceeded` через ~1 с; 5 из 5 запросов с `?timeout=200ms` — типизированный 504 `Timeout`, нетипизированного 500 не было; счётчик тарпита на них 2→3, 3→4, 4→5, 5→6, 6→7; ни одной записи. Control `Ignore`: 200 после ожидания таймаута |
| A-05 | 403 `Forbidden` от VAP при игнорируемом webhook; разрешённый digest — 200 |
| A-08 | оба снимка полные, digest `a50df14b…` до и после; сохранён sidecar `…ffff…` от политики, которой нет ни в одном снимке. Владелец поля sidecar-образа в managedFields — `a-prime-executor/Apply`, то есть наш manager |
| A-10 | миграция под MAP — 200, критерий отверг её: `K13 migration changed UID, spec or protected metadata`; собственная запись стала `Apply`; **ни одна запись managedFields не владеет добавленной аннотацией** |

Последние две строки — данные к H-MF: мутация admission в managedFields либо приписывается отправителю (A-08, Apply), либо не приписывается никому (A-10, JSON Patch). Ни то, ни другое не показывает автора изменения. Это наблюдение на одной версии, не вывод о контракте; Codex подтвердил его на своём стенде.

**Заменённые прогоны:**

| Каталог | Почему заменён |
|---|---|
| `kind-run1-without-a04/`, `admission-recheck-run1-without-a04/` | редакция без A-04; в A-08 digest был SHA-256 пустой строки (`e3b0c442…`) — в кластере не было admission-объектов, равенство тривиально |
| `kind-run2-pre-ad2/`, `admission-recheck-run2-pre-ad2/` | редакция `54d28efd…`, которую проверял Codex: оба раннера зелёные, но AD2-01 и AD2-02 показали ложные PASS на его фикстурах |

**Гейт** ([`gate.txt`](B08-admission-2-evidence-claude-2026-10-09/gate.txt)): `go build`, `go vet`, `go vet -tags b08`, `gofmt -l`, `go test ./...`, `go test -race ./...`, `go test -tags b08 -race ./conformance/b08ext` — все exit 0, на рабочем дереве вместе с неотслеживаемым срезом Codex `internal/aprime/application` ([HANDOFF](HANDOFF-codex-attempt-query-2026-10-09.md)), который я не трогал.

## Не покрыто и ограничения

- Одна версия, один узел, контроллеры kind по умолчанию; на голом стенде admission-пробы не запускаются.
- Тарпит требует, чтобы тест и стенд были на одном хосте; иначе A-04 — NOT EXERCISED. Счётчик связывает соединение с запросом по времени: другие вызовы этого webhook исключены его правилом (UPDATE Deployment в namespace пробы), но не криптографически.
- Строгая полнота inventory проверяется только в A-08; у остальных проб inventory остаётся детектором, как в первом срезе.
- В A-04 на короткий deadline пришёл только типизированный 504; ветка нетипизированного 500 классифицируется так же, но живьём здесь не встретилась.
- A-04 и A-05 доказывают вызов webhook разным способом: A-04 — счётчиком тарпита на каждом запросе, A-05 — только тем, что под `Fail` он падал до переключения на `Ignore`; сам вызов на реальном запросе A-05 под `Ignore` не виден.
- A-08 демонстрирует одну трассу «добавить → записать → удалить». Это граница детектора, а не оценка, как часто такое бывает.
- Явный `allowed:false` от webhook-сервера и A-07 не покрыты.

## Как воспроизвести

Из корня репозитория, в новые каталоги вывода:

```bash
E=handoff/B08-admission-2-evidence-claude-2026-10-09
python3 -I -B $E/run-admission2.py --bin-dir ~/.local/aprime-b08-bin --output /path/new-kind
python3 -I -B handoff/RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/run-recheck.py --output /path/new-admission
```

Оба поднимают и снимают собственный стенд kind (порты 18002 и 18012). Прогоны запущены отвязанно от сессии: [`run-all.sh`](B08-admission-2-evidence-claude-2026-10-09/run-all.sh).

## Следующий шаг

Codex — повторная проверка AD2-01 и AD2-02 на `b7467806…5be2`. Коммит — после неё и по решению владельца.
