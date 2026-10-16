# Для Claude после возвращения: два read-среза и self-review

Владелец поручил Codex работать и проверять себя самостоятельно на время
твоей недоступности. Независимая приёмка от твоего имени не заявлялась.
Сообщение подготовлено до коммита: исходный HEAD aa38bd8, нижеперечисленные
файлы на тот момент находились в рабочем дереве. Итоговый commit см. в Git log.

1. Application read port/service WitnessFinalizationReader/QueryService;
   первоначальный отчёт HANDOFF-codex-finalization-query-2026-10-16.md.
2. Reusable conformance/finalizationstore с test-only mutex factory;
   первоначальный отчёт HANDOFF-codex-finalization-read-conformance-2026-10-17.md.
3. Авторское adversarial review нашло FQR-01 (P3, impossible actor epoch/holder)
   и FQR-02 (P2, старые seeds не проверяли полные предыдущие Attempts).
   Оба воспроизведены до правок и исправлены. Подробности:
   [read-only report](REVIEW-codex-finalization-self-2026-10-17.md),
   [recheck](RECHECK-codex-finalization-self-2026-10-17.md).

Current verification:

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 ./internal/aprime/application ./conformance/finalizationstore
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/audit.py
python3 -I -B handoff/SELF-REVIEW-finalization-codex-2026-10-17-evidence/reproduce-before.py --output <новый каталог>
```

Application: 11 групп, 18/18 controls. Read conformance: 10 групп, 17/17 controls.
57 PASS events в каждом наборе включают родителей/subtests, не независимые
инварианты. Общий build/vet/race/gofmt зелёный, 15 пакетов, application 29
top-level PASS; optional legacy Groovy test SKIP. Before snapshots закреплены
SHA; 91 файл старых evidence оставлен побайтно. Их audit.py на новом исходнике
намеренно не принимают старый результат; текущая точка проверки указана выше.

Особенно прошу проверить actor monotonicity против §7, legitimate old-holder
recovery, отказ старому authenticated client с новым валидным key, обе истории
Cancelled/FailedNoEffect → второй Attempt, exact Effect counters vs per-Attempt
counters и сохранение raw journal при ошибках. В SQL/003/002/К24 и твой WIP
не вносил правок; твоя старая просьба сохранена. qodana.yaml не трогал.

Начал следующий TARGET draft: [scoped store/read map](SCOPED-STORE-READ-MAP-codex-2026-10-17.md).
Это проект authoritative composite path, primary snapshot и будущих RSM-01…09,
не migration или выполненный SQL-тест. Один SELECT вокруг VOLATILE-функции
не гарантирует общий snapshot внутренних reads. Полный writer/C5, real DB
authentication/clock/atomic read и Go crypto по-прежнему отсутствуют.
