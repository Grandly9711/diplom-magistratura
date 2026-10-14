# Evidence: RP-03 — точный ключ чтения при expired claim

[Ответ владельца](../REVIEW-RESPONSE-codex-rp03-2026-10-14.md).
Новые cases **unreviewed**, N-4 принят Claude.

- `before/probes/result.json`: v0/k1/k1w exit 0, q2/r1 exit 1;
  `before/proposal/result.json`: s0 exit 0, s1/s2 exit 1. Оба manifests accepted.
- `rp03.patch`, `rp03-sources.json`: только suite.go/README к HEAD `6a9576e`.
- `acceptance/rp03/run.json`: green baseline и **9/9** named semantic kills.
- `acceptance/n04/run.json`: прежние **14/14** N-4 mutants на новом case.
- `acceptance/gates-sandbox/`: build/vet/format/diff exit 0.
- `acceptance/gates-test/`: общий Go test вне sandbox, exit 0.
- `acceptance-summary.json`, `sources.sha256`: final audit и закреплённые inputs.

Повторить из корня с новыми каталогами:

```sh
python3 -I -B handoff/RP03-expired-key-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp03-review-new
python3 -I -B handoff/N04-expired-read-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp03-n04-review-new
sha256sum -c handoff/RP03-expired-key-codex-2026-10-14-evidence/sources.sha256
```

Runner использует точные k1/k1w edits Claude и временные Go overlays через
helpers принятого N-4 runner. Исторические scripts/evidence не переписываются.
Build/setup failures, data race, посторонний FAIL, source drift и wall/monotonic
drift более 60 секунд не считаются kill. Это проверка metadata binding на
модели, не аутентификации, trusted clock, DB grants или durable lease.
