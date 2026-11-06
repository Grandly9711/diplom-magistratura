# Evidence независимого ревью A-12 — 14.10.2026

[Решение и границы](../REVIEW-codex-b08-admission3-2026-10-14.md).
Код владельца не редактировался. Рассмотрены `admission_test.go`, связанный
план, точные К13 helpers, scope/inventory/cleanup и runner.

- `reviewed.diff`: полный рассматриваемый diff к HEAD 5eef776.
- `sources.sha256`: inputs B08 и stand scripts; совпадают с accepted run
  Claude и остались неизменными за независимый прогон и паузу.
- `kind/result.json`: свежий kind, baseline **58 PASS, 0 FAIL/SKIP**,
  четыре mutants и две negative fixtures отвергнуты по ожидаемым сообщениям.
  Runner exit 0, source drift/suspension нет, cleanup exit 0.
- `kind/baseline.txt`: raw requests/answers, свежие snapshots,
  AdmissionReview call records и inventory. Private keys и kubeconfig не
  копировались; caBundle в raw manifest содержит только публичный test CA.
- `kind/stand-manifest.txt`, `stand-up.txt`, `stand-status.txt`,
  `stand-down.txt`: версии, pinned node image, изоляция и удаление стенда.
- `kind/{a12-*,neg-a12-*}.txt` и `.diff`: каждый ожидаемый отказ отдельно.
- `kind/memory.tsv`: минимум MemAvailable 3,599,404 kB.
- `acceptance-summary.json`: проверка всех условий принятия и текущих hashes.

Повторить из корня с новым output directory, вне sandbox с запрещённым
Docker socket:

```sh
python3 -I -B handoff/B08-admission-3-evidence-claude-2026-10-14/run-admission3.py --bin-dir /home/user/.local/aprime-b08-bin --output /tmp/aprime-a12-independent-review-new
```

Runner владельца и его base helpers не изменялись. База использует -race;
mutants/fixtures — без -race. Снимается только созданный runner стенд;
evidence хранится отдельно от удаляемого state directory.
Результаты ограничены kind v0.33.0 / Kubernetes v1.37.0 на этом хосте.
B08/B3/B09, Guard/PEP, production NO_EFFECT и mutating webhook остаются открытыми.
