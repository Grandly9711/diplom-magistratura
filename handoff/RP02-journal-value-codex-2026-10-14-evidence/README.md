# Evidence: RP-02 использование фактов журнала — 14.10.2026

[Ответ владельца и ограничения](../REVIEW-RESPONSE-codex-rp02-2026-10-14.md).
Новый case — **unreviewed**. AP-02/N-3/RP-01 приняты независимым ревью Claude.

- `before/result.json`: неизменённый `probes.py` Claude на HEAD `0d79393`;
  g1/g2/g2l/g2c проходят прежний пакет, s1/s2/s2l/s2c обнаруживают обходы.
  Все результаты ожидаемые, source hashes до/после равны и совпадают с HEAD.
- `rp02.patch`, `rp02-sources.json`: три собственных файла относительно HEAD,
  обе стороны связаны SHA-256. B08 и `qodana.yaml` исключены.
- `acceptance/rp02/run.json`: зелёная база под `-race`, **9/9** semantic kills,
  оба исхода покрыты; контроль нулевого отказа load тоже зелёный.
- `acceptance/{rp01,replay,store-contract,commit-recovery,query-recovery}/run.json`:
  прежние **79/79** вариантов на новом case, hashes совпадают с текущим кодом.
- `acceptance/gates-sandbox/checks.json`: build/vet, vet `-tags b08`,
  format/diff, shell syntax и четыре fake-command набора — все exit 0.
- `acceptance/gates-unsandboxed/checks.json`: общий test и test-race — exit 0;
  legacy httptest требует разрешённых локальных TCP-портов.
- `acceptance-summary.json`: аудит manifests/logs/hashes после возобновления;
  содержит отличие нового B08-среза Claude от общего gate snapshot.
  Это отличие не касается RP-02; общие gates не являются ревью B08 среза 4.
- `sources.sha256`: итоговые собственные code/doc sources и runner/helper
  dependencies для независимой перепроверки. Исторические gate manifests
  не перезаписаны при подготовке этого пакета.

Повторить из корня с новыми выходными каталогами:

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/RP02-journal-value-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp02-review-new
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/RP01-journal-gates-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp02-rp01-review-new
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-rp02-replay-review-new
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-rp02-store-review-new
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-rp02-commit-review-new
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/STORE-QUERY-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-rp02-query-review-new
sha256sum -c handoff/RP02-journal-value-codex-2026-10-14-evidence/sources.sha256
```

RP-02 runner использует точные g1/g2/g2l/g2c из неизменённого `probes.py`
Claude и hash/log helpers AP-02 runner. Digests этих файлов записаны в
`run.json`. Overlays живут во временных каталогах; repository Go sources
не переписываются. Нужны зелёная база, named semantic FAIL и diagnostic;
build failure/data race/source drift не считаются kill. Refusal control
проверяет допустимость отказа load с нулевым snapshot при расхождении истории.

Исторический before-run повторяется на исходной стороне `rp02.patch`,
совпадающей с HEAD. Запуск старого `probes.py` на исправленном наборе меняет
ожидаемые исходы g1/g2/g2l/g2c; для текущего набора используйте новый runner.
Это evidence модели и suite, не PostgreSQL, durability или криптография.
