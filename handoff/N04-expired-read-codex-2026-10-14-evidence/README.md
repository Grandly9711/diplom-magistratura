# Evidence: N-4 — expired claim остаётся пригодным для inspection

[Handoff и границы](../HANDOFF-codex-expired-claim-read-2026-10-14.md).
Новый контракт/cases/fixture fix **unreviewed**; прежние AP-02/RP-01/RP-02/N-5
приняты независимым ревью Claude.

- `before/result.json`: неизменённый `query_probes.py` Claude на HEAD
  `b49e39f`; q2 (отказ чтения по expiry) проходит все прежние reference suites.
- `red/result.json`, `new-cases-before-fixture-fix.txt`: после новых cases
  fresh replacement claim не может commit из-за sticky synthetic expiry flag.
- `green/`: исправление одного fixture flag делает пакет зелёным; промежуточный
  прогон до дополнительной проверки service proposal. Финальная база — ниже.
- `n04.patch`, `n04-sources.json`: только девять собственных файлов к HEAD,
  без A-13 Claude или `qodana.yaml`, стороны diff связаны SHA-256.
- `acceptance/n04/run.json`: зелёный core/application/store baseline под
  `-race`, все пять новых cases PASS; **14/14** именованных semantic kills.
- `acceptance/{n05,rp01,replay,store-contract,commit-recovery,query-recovery}/`:
  **90/90** прежних нарушений обнаружены на новом fixture/cases. N-5 включает
  девять RP-02, поэтому старый RP-02 runner отдельно не дублировался.
- `acceptance/gates-sandbox/`: build/vet/format/diff exit 0.
- `acceptance/gates-tests/`: общий Go test/test-race вне sandbox, exit 0.
- `acceptance/gates-tests-sandbox/`: legacy httptest TCP socket отказал;
  этот прогон не является accepted evidence.
- `acceptance-summary.json`: аудит final manifests/logs/hashes после среза.
- `sources.sha256`: финальные code/doc sources, новый runner и его helpers.

Повторить из корня с новыми output directories:

```sh
python3 -I -B handoff/N04-expired-read-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-n04-review-new
python3 -I -B handoff/N05-cache-control-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-n04-n05-review-new
python3 -I -B handoff/RP01-journal-gates-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-n04-rp01-review-new
python3 -I -B handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-n04-replay-review-new
python3 -I -B handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-n04-store-review-new
python3 -I -B handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-n04-commit-review-new
python3 -I -B handoff/STORE-QUERY-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-n04-query-review-new
sha256sum -c handoff/N04-expired-read-codex-2026-10-14-evidence/sources.sha256
```

Новый runner использует точные expired-read/cache edits из `query_probes.py`
Claude и hash/log helpers AP-02. Hashes helper dependencies закреплены в
manifest; Go sources не переписываются, overlays временные. Kill требует
конкретного named semantic FAIL, без чужого FAIL, build/setup error, race
или wall/monotonic drift больше 60 секунд. Проверен только synthetic expiry
flag: authentication, trusted clock и реальный DB lease protocol не испытаны.
