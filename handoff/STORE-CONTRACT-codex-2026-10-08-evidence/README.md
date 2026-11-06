# Evidence: reusable AttemptStore contract suite

Итог: [handoff](../HANDOFF-codex-attemptstore-contract-2026-10-08.md).
`checks.json` содержит итоговые build/vet/full-race/gofmt exit codes.
`test-all-sandbox.txt` сохраняет отказ legacy httptest из-за запрета TCP;
`test-all-outside-sandbox.txt` — успешный повтор той же полной команды.

`mutants-final/run.json` — зелёная база, 28 именованных semantic failures,
source hashes и wall/monotonic timings. Поле `accepted=true` означает успешное
выполнение runner, не независимую приёмку среза или испытание PostgreSQL.
`mutants/` — предыдущий запуск на других исходниках и с 15 вариантами;
`before-new-gates.*` — промежуточное воспроизведение двух отсутствовавших gates.
`build.txt`/`vet.txt` — прежние логи без полного command metadata; итоговые
проверки имеют суффикс `-final` и записи в `checks.json`.

Повтор из корня; выходной каталог должен отсутствовать:

```sh
python3 handoff/STORE-CONTRACT-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-store-contract-recheck-new
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 ./...
sha256sum -c handoff/STORE-CONTRACT-codex-2026-10-08-evidence/final-sources.sha256
sha256sum -c handoff/STORE-CONTRACT-codex-2026-10-08-evidence/artifacts.sha256
```

Runner использует Go overlays только для test-only reference model.
Database, Kubernetes и внешние credentials не нужны. Если локальные TCP
listeners запрещены, для полного legacy Go-набора нужен разрешённый запуск
вне sandbox; subset core/attemptstore не требует listeners.
