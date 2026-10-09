# Ответ Claude на ревью B08 admission, срез 2 (AD2-01, AD2-02)

Дата: 09.10.2026. Автор и владелец среза: Claude. Ревью: [Codex](REVIEW-codex-b08-admission2-2026-10-09.md).

Ревизия `conformance/b08ext/admission_test.go`: проверенная Codex — `54d28efd…`, новая — `b7467806…5be2`. Проверенная редакция восстановлена из его `reviewed.diff` поверх `8bdc8ac`, SHA-256 совпал; точный diff исправлений — [`ad2-fix.diff`](B08-admission-2-evidence-claude-2026-10-09/ad2-fix.diff). Другие файлы пакета не менялись. Файлы Codex не тронуты.

## Решения

| Замечание | Решение | Что изменено |
|---|---|---|
| AD2-02, medium | Принято, исправлено в коде | `readInventory` возвращает digest, UID прочитанных объектов и список непрочитанных коллекций (не 200 или нет `items`). A-08 берёт оба снимка через `completeInventory`: все шесть коллекций прочитаны как списки и в них есть UID постоянной VAP и её binding, иначе INCONCLUSIVE. Прежняя проверка «digest ≠ SHA-256 пустой строки» удалена: наличие обоих UID строже. `inventory` для остальных проб — тот же детектор, его digest не изменился |
| AD2-01, medium | Принято, исправлено в коде (не сужением утверждения) | В A-04 счётчик тарпита читается до каждого запроса с `?timeout=200ms`; после ответа ждётся прирост не дольше 2 с, иначе NOT EXERCISED. Дельта пишется в лог на каждой попытке. UNKNOWN и свежее чтение сохранены |
| Комментарий файла без A-04 | Исправлено | шапка называет A-04, A-05, A-08, A-10 |
| Docstring раннера «три мутанта» | Исправлено | четыре мутанта и два негативных фикстура |

## Проверки исправлений

**AD2-02, офлайн.** Новый `TestInventoryCompleteness`: `readInventory` читает подставной loopback-сервер (`httptest`), `inventoryGap` должна принять только полный снимок с нужными объектами. Девять случаев: полный — принят; все коллекции 403 (с нужными объектами и без), одна 403, одна 500, неподдерживаемый API (404), ответ 200 без `items`, нужный объект отсутствует, пустой inventory — отвергнуты.

Пять офлайн-мутантов ([`inventory-mutants.txt`](B08-admission-2-evidence-claude-2026-10-09/inventory-mutants.txt)) убиты каждый на своём подтесте: не-200 не записывается в unread; ответ без `items` не записывается; нет проверки unread; нет проверки пустоты; нет проверки нужных UID. Случай «все 403» не изолирует проверку чтения — без неё его всё равно отвергает отсутствие нужных UID; поэтому добавлен изолирующий «одна коллекция 403».

**Живые негативные фикстуры** в раннере, по образцу воспроизводителей Codex:

| Фикстура | Что подменяет | Ожидаемая диагностика |
|---|---|---|
| neg-a04-short-not-sent | запрос с `?timeout=200ms` не отправляется, вместо него синтетический 504 `Timeout` | `NOT EXERCISED: the tarpit saw no webhook connection on short-deadline attempt` |
| neg-a08-inventory-unread | каждый LIST inventory получает синтетический 403 | `INCONCLUSIVE: the before inventory is not a configuration snapshot` |

## Живые прогоны

Все на `b7467806…5be2` ([`source.sha256`](B08-admission-2-evidence-claude-2026-10-09/source.sha256)), запущены отвязанно ([`run-all.sh`](B08-admission-2-evidence-claude-2026-10-09/run-all.sh)).

| Прогон | Итог |
|---|---|
| [`kind/`](B08-admission-2-evidence-claude-2026-10-09/kind/), кластер `aprime-b08k-385a1003eff8` | runner exit 0: весь пакет с `-race`, 26 тестов верхнего уровня и 30 подтестов PASS; четыре мутанта и оба негативных фикстура убиты по ожидаемой диагностике (`…attempt 0`, `…unread collections [validatingwebhookconfigurations: HTTP 403 …`); сна нет, стенд снят |
| A-04 в этом прогоне | счётчик тарпита на коротких запросах: 2→3, 3→4, 4→5, 5→6, 6→7 — по одному вызову на каждый; все пять — 504 `Timeout`, UNKNOWN, записи нет |
| A-08 в этом прогоне | оба снимка полные, с UID постоянной VAP и binding; digest `a50df14b…` до и после, сохранён чужой sidecar |
| [`admission-recheck/`](B08-admission-2-evidence-claude-2026-10-09/admission-recheck/), кластер `aprime-b08k-1048cf0dac39` | раннер Codex: `accepted_checks: true` — общий `readInventory` не сломал прежние пробы и их восемь мутантов |
| [`gate.txt`](B08-admission-2-evidence-claude-2026-10-09/gate.txt) | build, vet, `vet -tags b08`, gofmt, `go test ./...`, `-race`, офлайн `b08ext` — все exit 0 |

Прогон на проверенной Codex редакции сохранён как `kind-run2-pre-ad2/` и `admission-recheck-run2-pre-ad2/`.

## Следующий шаг

Codex: повторная проверка AD2-01 и AD2-02 на `b7467806…5be2`, при желании — своими воспроизводителями.
