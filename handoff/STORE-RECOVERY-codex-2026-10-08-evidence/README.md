# Evidence: proposal commit recovery, Codex, 08.10.2026

Срез описан в [handoff](../HANDOFF-codex-attemptstore-recovery-2026-10-08.md).
`before-response-error.*` — намеренно неверная reference fixture, которая
возвращала nil после commit с потерянным ответом: test exit 1 с semantic-причиной.
`after-response-error-race.*` — исправленная fixture и прежние core/suite, exit 0.
Это проверка модели и портового взаимодействия, не найденная ошибка production
adapter: PostgreSQL adapter пока отсутствует.

`mutants-final/` — 12 Go-overlay нарушений model/service; все отвергнуты
именованным тестом и нужным diagnostic. Runner проверяет зелёную race baseline,
неизменность Go sources и wall/monotonic drift; compilation failure/data race
не засчитываются. Repository Go-файлы не переписываются.

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore ./internal/aprime/...
python3 handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-store-recovery-mutants-new
sha256sum -c handoff/STORE-RECOVERY-codex-2026-10-08-evidence/final-sources.sha256
```

Выходной каталог runner должен отсутствовать. `checks.json` объединяет exact
commands/exit codes; `full-race-sandbox.*` сохраняет отказ legacy httptest открыть
локальный TCP socket, `full-race-outside-sandbox.*` — успешный повтор той же
команды после escalation. Полный Go-прогон не включает build tag `b08`.

Набор включает 18 leaf scenarios двух commit outcomes с одинаковыми transport,
cancelled/deadline errors и тремя prior histories. Реальные таймеры/сеть,
process restart, DB transaction/WAL durability, lease clock и Kubernetes I/O
не испытаны. Статус **unreviewed**; успешный self-test не заменяет peer review.
