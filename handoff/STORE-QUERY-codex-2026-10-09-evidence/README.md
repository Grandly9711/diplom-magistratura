# Evidence: AttemptStore query recovery

Срез начат 09.10.2026, завершён 14.10.2026.
[Handoff](../HANDOFF-codex-attemptstore-query-recovery-2026-10-09.md) описывает
изменения и ограничения. Новый набор **unreviewed**; все результаты относятся
к mutex-модели и переоткрытым клиентам над общей памятью.

- `mutants/`, `mutants-final/` — прежние принятые прогоны 09.10.
- `recheck-2026-10-14/run.json` — принятый повтор на текущих исходниках:
  зелёный baseline, 28 конечных сценариев, 12/12 semantic mutation failures.
  `sources_before`/`sources_after` совпадают; overlays не переписывают Go-файлы.
- `gates-2026-10-14-sandbox/checks.json` — build/vet, форматирование,
  синтаксис shell и четыре fake-command tests зелёные. Общие test/test-race
  упали из-за запрещённых sandbox локальных TCP listeners; логи сохранены.
- `gates-2026-10-14-unsandboxed/checks.json` — повтор только test/test-race
  вне sandbox, оба exit 0. Source hashes вокруг каждого гейта совпадают.
- `slice.patch` — полный diff шести файлов `conformance/attemptstore` к HEAD,
  включая новые `query_recovery*.go` и AP-01 fix; не весь общий рабочий diff.

Go `go1.27.1 linux/amd64`, `GOCACHE=/tmp/diplom-go-cache`.
Команды и точные exit codes находятся в JSON и одноимённых `.txt` логах.
Повтор из корня repository, каждый output directory должен быть новым:

```sh
python3 -I handoff/STORE-QUERY-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-store-query-review-new
python3 -I handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-placement-review-new
python3 -I handoff/STORE-QUERY-codex-2026-10-09-evidence/run-checks.py --output /tmp/aprime-store-query-gates-new
```

Для общего Go-гейта нужны разрешённые локальные TCP listeners существующих
`httptest`; внешний кластер/БД runner не запускает. Tagged live B08,
PostgreSQL и process crash/durability этим срезом не испытаны.
