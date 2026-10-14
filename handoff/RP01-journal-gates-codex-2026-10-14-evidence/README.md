# Evidence: RP-01 runtime journal gates — 14.10.2026

[Ответ владельца и ограничения](../REVIEW-RESPONSE-codex-rp01-2026-10-14.md).
Новые cases/hook — **unreviewed**; прежние AP-02/N-3 приняты Claude.

- `before/result.json`: неизменённый `probes.py` Claude; p1/p2 проходят старый
  набор, c1/c2 обнаруживают пропуски, остальные результаты ожидаемые.
- `rp01.patch`: четыре файла относительно точного принятого AP-02.
  `rp01-sources.json` связывает обе стороны diff с SHA-256; baseline совпадает
  с `REVIEW-claude-effect-event-replay-2026-10-14-evidence/sources.sha256`.
- `acceptance/rp01/run.json`: новая база зелёная под `-race`, **10/10**.
- `acceptance/{replay,store-contract,commit-recovery,query-recovery}/run.json`:
  повтор всех прежних **69/69** вариантов на новом hook/cases.
- `acceptance/claude-query-probes/result.json`: кэширующий reopened client
  обнаружен; N-4 остаётся неопределённым, все результаты ожидаемые.
- `acceptance/gates-sandbox/checks.json`: build/vet, vet `-tags b08`,
  format/diff, shell syntax и четыре fake-command набора — все exit 0.
- `acceptance/gates-unsandboxed/checks.json`: общий test и test-race, exit 0.
  Для существующего httptest необходим доступ к локальным TCP-портам.
- `acceptance-summary.json`: все manifests приняты, hashes неизменны
  во время каждого прогона и совпадают с текущими исходниками после паузы.

Повторить из корня, с новыми output directories:

```sh
python3 -I -B handoff/RP01-journal-gates-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp01-review-new
python3 -I -B handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp01-replay-review-new
python3 -I -B handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-rp01-store-review-new
python3 -I -B handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-rp01-commit-review-new
python3 -I -B handoff/STORE-QUERY-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-rp01-query-review-new
python3 -I -B handoff/STORE-QUERY-codex-2026-10-09-evidence/run-checks.py --output /tmp/aprime-rp01-gates-review-new
```

Runner использует Go overlays в temporary directories и общие hash/log
helpers AP-02 runner, чей digest записан. Repository Go-файлы не
перезаписываются. Требуются зелёная база, конкретный named FAIL и diagnostic;
build failure, data race и source drift не считаются kill.
Это проверка модели и чувствительности набора, не SQL или durability.
