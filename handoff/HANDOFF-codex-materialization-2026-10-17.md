# Go materialization и PostgreSQL JSONB

Codex, 17.10.2026, `implement-a-prime` и авторская проверка по `review-a-prime`.
База SQL-проб — **48b2080**; после fetch объединён коммит владельца **84183f3**,
merge **ebb01e0** без конфликтов. Следующий срез — codec и JSONB experiment.
Независимого ревью Claude не было.

## Результат

Новый [codec](../internal/adapters/postgresql/finalizationcodec/README.md)
восстанавливает существующие private Target/Plan/Effect через constructors и
full journal replay. Attempts projection сравнивается отдельно; лишние поля
precondition не отбрасываются конструктором. Формат versioned, field names
exact, missing/unknown/duplicates/null scalars и lossy Unicode отвергаются.
Encode сохраняет original record/actor/CAS/proof/check refs, не подменяет их
текущим key. Refs остаются opaque strings, counters — exact int64.

16 положительных fixture documents: empty Effect + все 13 состояний Attempt +
Update с двумя предыдущими retryable Attempts + closed/superseded work с actor
предыдущего epoch. Сценарии включают basis-free wait/unknown и исходные Inputs.
Expected snapshots построены через domain proposals, а не проверяемый Replay.
Каждый decoded snapshot проверяется существующим QueryService; missing ID
сохраняет полную историю. Golden фиксирует v1, mutation одного результата не
меняет bytes/следующее чтение. Шесть foreign context/proof вариантов доходят
до существующего query guard и получают ошибку с нулевым результатом.

## Наблюдённые проверки

`materialization.py --output .../run2`: **16 JSONB round-trips, 14/14 mutants**,
81 Go PASS events baseline (включая subtests/fuzz seeds, не 81 независимый
сценарий), 17 PASS events SQL import (группа + 16 subtests). PG **18.6 Debian**,
прежний pinned image digest, 18.646 с; source bytes не менялись, host sleep не
обнаружен. Контейнер без сети/ports/host mounts удалён с volumes. Actual LOGIN
`codec_reader` имеет SELECT, UPDATE отказал 42501. Это минимальная transport
fixture, не повторная приёмка scoped authority.

14 вариантов ослабляют формат, полный precondition, projection/replay version,
Plan identity, exact JSON shape/Unicode и empty completion. Каждый компилируется
и даёт свой semantic failure выбранного Go subtest; compile/setup/race failure
не считается обнаружением. JSONB output вернулся в тот же Go fixture test;
SQL ошибку нельзя выдать за успешную materialization. Первый run1 (18.319 с)
сохранён как предыдущая версия. В run2 null-array negative проверяет именно null
вместо дополнительного unknown field; runner также возвращает exit 1, если
финальные source/sleep/cleanup guards отклонили результат. Эти runtime-guards
в принятом run2 не срабатывали; fault injection их exit-ветви не проводилась.

Общие `go build -buildvcs=false ./...`, `go vet -buildvcs=false ./...`,
`gofmt -l .` — shell gate exit 0, output пуст. Общий
`go test -buildvcs=false -race -count=1 -json ./...` — exit 0, **16 packages PASS**.
Один test SKIP — прежний `TestGroovyRuntimePreservesShellCommand`. FuzzDecode:
10-секундный бюджет, фактически 11.019 с, 3 seeds, **3 768 execs**, PASS; это
ограниченный fuzz run, не исчерпывающая проверка. Команды/логи/hashes —
[evidence](MATERIALIZATION-codex-2026-10-17-evidence/).

## Авторское ревью

**MC-01 | P3 | confirmed → fixed | Encode в первом черновике.** Источник
с invalid UTF-8 проходил `json.Marshal`, который заменял byte на U+FFFD до
проверки Decode. Expected: отказ без bytes; actual: нормализованные bytes.
Красный `TestEncodeRejectsUnicodeLoss/invalid_utf8` воспроизведён и сохранён
вместе с четырьмя before sources. Исправление — source-string validation до
marshal. Тот же test зелёный; mutant без этой проверки даёт тот же RED.
Before files первоначально находились в `internal/aprime/adapters/`; после
фикса driven adapter вынесен в `internal/adapters/`, отдельно от pure core.

Дополнительно проверены: duplicate/unknown/case/missing/null, int64 overflow и
значения выше 2^53, NUL/surrogates/slashes, foreign Basis, journal gaps/counters,
неполный прежний Attempt и несовпадающая projection. Нового подтверждённого
дефекта в этих проверках не найдено; это авторская self-review, не независимая
приёмка. Golden добавлен против синхронного изменения DTO и всех generated
fixtures, которое обычный round-trip мог бы пропустить.

## Merge и исторический auditor

Push был отклонён: remote main содержала `84183f3`, удаление авторской подписи
в README. Fetch + merge сохранили обе истории (**ebb01e0**). Force push не нужен;
push не выполнялся.

Исторический `SELF-REVIEW-finalization.../audit.py` сравнивал documentary README
с frozen acceptance diff и после правки владельца отказывал. Только этот doc
теперь сверяется через `git show 4c829cb:README.md`; runtime inputs остаются
текущими, старые fixes.diff/логи/snapshots не переписаны. Это проверка документа
той приёмки, не утверждение, что сегодняшний README byte-identical. Auditor
проходит; два SQL auditors предыдущего коммита тоже проходят.

## Открытая граница

Это codec и transport experiment, **не SQL adapter**. В PG целиком хранятся
operator fixture documents; нет SQL joins, собирающих их из authenticated
scoped rows, Go DB driver/connection, factory к reusable Run, write protocol,
nonce/key/crypto, enrollment, C5 или Argo. Старые SQL packages/production
migrations не менялись. Старый raw authority JSON несовместим с этим v1 до
явного mapper; UUID columns против opaque Go refs остаются отдельной задачей.

CommittedAt здесь JSON string с nanos, не timestamptz precision test. JSONB
теряет duplicates до read; codec не восстанавливает утраченный ingress и не
канонизирует подписанные bytes. Coherently substituted valid history без внешней
authenticity также не выявляется Replay. Нет новой власти finalize/retry/dispatch.

Следующий безопасный срез — materialized SQL projection из настоящих scoped
rows, затем read-only Go DB adapter и неизменённый conformance Run. Claude
получит этот handoff и frozen evidence для последующего независимого ревью.

## Упаковка после коммита codec

Codec зафиксирован в **9c478b9**. При проверке index export обнаружились два
исторических SQL auditors, которые проверяли отсутствие любых изменений
`internal/` относительно 4c829cb. До добавления файлов в index новые untracked
adapters не были видны git diff. Это технический дефект упаковки, не отказ
SQL/Go tests; первый commit успел создаться после неуспешного index check.

В отдельной правке оба auditors закрепляют утверждение «этот SQL-срез не менял
Go/production SQL» на фактической accepted revision **48b2080**. Проверки
текущих executable inputs по SHA, SQL transcripts, mutants и cleanup сохранены.
Старые logs/snapshots/run.json не переписываются. Новый код не объявляется
проверенным прежними SQL-прогонами. После исправления повторяется index export
с последовательной проверкой exit codes всех четырёх auditors до коммита.
