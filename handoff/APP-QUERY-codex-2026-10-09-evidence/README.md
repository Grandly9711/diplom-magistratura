# Evidence: Codex Attempt query, 09.10.2026

См. [handoff](../HANDOFF-codex-attempt-query-2026-10-09.md) для границы реализации.
Сохранённые логи относятся к application/port fixtures и offline checks.

- `before-sources.sha256`, `red-query.{json,txt}` — paused WIP и воспроизведённый
  red run до подключения snapshot validation.
- `sources.sha256`, `application.patch` — итоговые шесть application Go files;
  patch — полный снимок нового package, не incremental diff к paused WIP.
- `green-application-core-store.{json,txt}` — race run core/application и обоих
  conformance/attemptstore suites; `counts.json` — подсчёт PASS/SKIP из логов.
- `query-mutants/` — первая непринятая попытка (см. описание ошибки конструкции
  erase-dispatch-marker в handoff); `query-mutants-final/` — принятый run 31/31.
- `proposal-mutants/` — принятый повтор прежних 23 proposal mutants на новом коде.
- `checks.json` и одноимённые `.txt` — общий гейт, sandbox failure сохранён отдельно.
- `gate-sources-{before,after}.json` — одинаковые 109 source/module/shell hashes
  вокруг последних full-race, tagged-offline и fake shell checks. Build/vet/plain
  test были выполнены раньше этого manifest; application hashes совпадают с
  принятыми mutation runs.

Из корня repository:

```sh
GOCACHE=/tmp/diplom-go-cache python3 handoff/APP-QUERY-codex-2026-10-09-evidence/run-query-mutants.py --output /tmp/aprime-query-review-new
GOCACHE=/tmp/diplom-go-cache python3 handoff/APP-ATTEMPT-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-proposal-review-new
```

Output directories должны быть новыми. Mutants применяются временными Go
overlays, source files не меняются. Baseline должен быть зелёным; compilation
error, data race, source drift или обнаруженная host suspension не принимаются
как kill. Runner проверяет named FAIL и заданную semantic diagnostic.
