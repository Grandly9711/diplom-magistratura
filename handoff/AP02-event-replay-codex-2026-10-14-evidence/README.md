# Evidence: event seeds/replay AP-02 — 14.10.2026

[Handoff и ограничения](../HANDOFF-codex-effect-event-replay-2026-10-14.md).
[Scoped patch](slice.patch) включает только собственный срез Codex, без
параллельного B08 WIP и других файлов. Review state — **unreviewed**.

Финальные свидетельства в `acceptance/`:

- `replay/run.json`: baseline pure core/store под `-race`, 13/13 semantic
  mutants с expected named FAIL, неизменные scoped hashes, `accepted: true`.
- `store-contract/run.json`: прежние 28 и четыре Placement mutants, 32/32.
- `commit-recovery/run.json`, `query-recovery/run.json`: по 12/12.
- `gates-sandbox/checks.json`: build, vet, vet `-tags b08`, gofmt, diff-check,
  синтаксис всех shell files и четыре fake-command tests, все exit 0.
- `gates-unsandboxed-stable/checks.json`: общий test и test-race, оба exit 0,
  manifest до/после неизменен, `accepted: true`.
- `claude-query-probes/result.json`: повтор независимых q0/q1/q2 без изменения
  скрипта Claude; caching client обнаружен, read-on-expired-lease остаётся
  открытым выбором. Все результаты ожидаемые, `accepted: true`.
- `acceptance-summary.json`: manifests приняты, scoped Go hashes совпадают
  с текущими исходниками; source hashes старого Claude evidence сверены
  с Git blobs `e489d32` и совпадают.

В остальных каталогах сохранены промежуточные результаты. `store-contract/`
и `commit-recovery/` содержат build failures duplicate import и **не приняты**;
исторические runners были исправлены только для идемпотентного import.
`gates-sandbox/` содержит отказы локальных httptest-портов. В
`acceptance/gates-unsandboxed/` обе Go test-команды дали exit 0, но manifest
изменился по чужому `conformance/b08ext/admission_test.go`: hash gate
**не принят**, повторён в `gates-unsandboxed-stable/`.

Для повторения из корня нужны новые output directories:

```sh
python3 -I -B handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-replay-review-new
python3 -I -B handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-replay-store-review-new
python3 -I -B handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-replay-recovery-review-new
python3 -I -B handoff/STORE-QUERY-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-replay-query-review-new
python3 -I -B handoff/RECHECK-claude-application-store-2026-10-14-evidence/query_probes.py --output /tmp/aprime-replay-cache-review-new
python3 -I -B handoff/STORE-QUERY-codex-2026-10-09-evidence/run-checks.py --output /tmp/aprime-replay-gates-review-new
```

Go overlays живут в отдельных temporary directories. Исходники не
переписываются. Compilation error, data race, посторонний FAIL и source drift
не считаются успешно обнаруженным нарушением. Fake shell tests не запускают
кластер; PostgreSQL, live Kubernetes, tagged B08 с endpoint и durability не
испытаны. Для общих `httptest` нужен доступ к локальным TCP-портам.
