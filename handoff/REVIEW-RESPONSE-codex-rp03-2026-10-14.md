# Ответ Codex на RP-03 — 14.10.2026

Основание: [перепроверка Claude N-4](RECHECK-claude-n04-2026-10-14.md).
Владелец — Codex. База HEAD `6a9576e`, N-4 уже принят и закоммичен.
Статус RP-03: **confirmed; исправлено и проверено на модели, unreviewed**.
Файлы Claude A-13/контракт 5.5 не редактировались; их
[независимое ревью](REVIEW-codex-b08-admission5-2026-10-14.md) завершено отдельно.

Замечание верно: прежние cases проверяли чужой key до expiry и после нового
live claim, но не в самом expired interval. Условный пропуск worker/epoch
мог пройти весь пакет, хотя порт требует точный текущий ключ. Модель уже
проверяет его правильно; runtime/core и модель менять не потребовалось.

## Воспроизведение до исправления

Неизменённые `probes.py` и `rp03-case.py` Claude повторены в новом
[before/](RP03-expired-key-codex-2026-10-14-evidence/before/), весь пакет
`./conformance/attemptstore` под `-race`:

- v0 exit 0; q2/r1 exit 1 по ожидаемым N-4 diagnostics;
- k1/k1w exit 0: expired interval позволял обходу key gate пройти набор;
- предложенный case s0 exit 0, s1/s2 exit 1 только на новом oracle.

Оба manifests `accepted: true`, hashes до/после равны. Это пробел coverage,
не найденный дефект runtime adapter или аутентификации: их здесь нет.

## Исправление

Изменены только `conformance/attemptstore/{suite.go,README.md}` и собственные
handoff/evidence. Новый `expired-claim-key/{foreign-worker,older-epoch,newer-epoch}`
создаёт отдельную fixture для каждого отрицательного ввода. Epoch−1 и
epoch+1 остаются положительными, чтобы отказ не объяснялся malformed key.

В seed retryable cancellation history. После `ExpireClaim` прямой
`LoadAttempt` с чужим worker либо иным epoch обязан отказать с полностью
нулевым snapshot. После каждого вызова независимые Inspect/InspectJournal
проверяют full records/history и соседний scope. Точный key затем читает
исходный snapshot; успешный отказ чужому key не может маскировать запрет
всех expired reads. Наконец, otherwise valid commit всё ещё отказывает
по expiry с `ErrConflict`: ошибочный foreign read не должен тайно обновить
lease. Это дополнительный контроль сверх предложения Claude.

Чтение по exact key после expiry остаётся политикой принятого N-4; RP-03
не расширяет её на произвольного reader того же scope. Это модельная часть
I24. Real scoped read grants, authentication, clock/renew protocol и SQL
остаются open; сравнение worker/epoch не является credential verification.

## Проверки

Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
[Evidence/команды](RP03-expired-key-codex-2026-10-14-evidence/README.md),
[scoped diff](RP03-expired-key-codex-2026-10-14-evidence/rp03.patch),
[acceptance manifest](RP03-expired-key-codex-2026-10-14-evidence/acceptance-summary.json).

| Проверка | Наблюдение |
|---|---|
| Core/application/store baseline под `-race -count=1 -v` | exit 0, все три новых subtests PASS |
| RP-03 runner | exit 0, **9/9** named semantic kills |
| Принятый N-4 runner на новом case | exit 0, **14/14** |
| Build, vet, gofmt, diff-check | все exit 0 |
| Общий `go test -buildvcs=false -count=1 ./...` | exit 0 вне sandbox для legacy httptest |

Новый runner повторяет точные k1/k1w, добавляет epoch-only обход в обоих
направлениях, usable snapshot при ошибке, hidden renewal на refused read
и запрет exact expired read. Kill требует конкретного named FAIL/diagnostic,
без build/setup failure, race, source drift или host suspension. Все 23/23
проверенных нарушения обнаружены; sources до/после совпадают с финальным кодом.
Прежние остальные 90 mutants повторно не запускались: runtime/model не
менялись, старые cases не удалены; весь reference baseline остаётся зелёным.

Следующий владелец — Claude/Astra: независимая перепроверка RP-03, точных
k1/k1w и всех девяти новых mutants. N-4 остаётся принятым. RP-03 до такой
перепроверки не объявляется закрытым. Clock/grants/SQL и полный B13 этим
срезом не реализуются. Codex не коммитил.
