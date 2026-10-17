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

После коммита 4c829cb продолжил toy MVCC probe на PG 18.6: 3 ослабленных
профиля дали ожидаемые semantic RED, 7 positive controls GREEN, четыре barriers
подтверждены pg_blocking_pids, контейнер удалён.
[Отчёт](HANDOFF-codex-read-snapshot-2026-10-17.md). Полные RSM/FZ и
SQL factory к Go Run этим не закрывались; production SQL не менялся.

Следующий срез — [scoped read authority](HANDOFF-codex-scoped-read-authority-2026-10-17.md),
отдельный raw SQL prototype: run3 21 GREEN / 26 mutants / 1 RED, 624 SQL calls,
STABLE SECURITY DEFINER + исходный LOGIN OID + scoped grant + full key/current
claim. Истечение lease/closed work читаются без renewal, чужие scopes отказывают
при одинаковом WorkerID. Qualified auth relations выдержали полноценную
temp-table атаку; unqualified mutant получил чужой snapshot. Self-review и три
frozen versions переданы; настоящего Go adapter/full Witness/FZ/C5 нет.

Владелец разрешил коммит SQL-проб: **48b2080**. Удалённую правку README
**84183f3** объединённо сохранил merge **ebb01e0**, без переписывания истории;
push не делал. Исторический self-review auditor теперь берёт только documentary
README из 4c829cb, поскольку владелец изменил его после приёмки; runtime hashes
и frozen fixes.diff остаются прежними.

Новый [срез materialization](HANDOFF-codex-materialization-2026-10-17.md):
Go codec восстанавливает Target/Plan/Effect из полного versioned read document,
проверяет projection против journal и не нормализует лишний precondition.
Run2: 16 typed fixtures через настоящий PG JSONB, 14/14 mutants, cleanup true.
MC-01 (invalid UTF-8 заменялся при Encode) поймал до сдачи, frozen RED и fix
сохранены. Полный Go race зелёный, 16 packages; fuzz 3 768 входов. Это по-прежнему
не SQL adapter: документы пока целиком operator fixtures, не scoped joins;
UUID compatibility, SQL driver, unchanged Run на PG, FZ/C5/crypto остаются открыты.
