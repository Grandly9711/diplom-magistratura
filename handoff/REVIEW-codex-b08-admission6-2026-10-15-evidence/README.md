# Независимое evidence Codex: A-14

База `89e04df`, локальная дата 15.10.2026. Владельческие исходники не менялись.
Решение и границы — в [ревью](../REVIEW-codex-b08-admission6-2026-10-15.md).

- `reviewed.diff`, `slice-audit.json`, `sources.sha256`: два рассмотренных
  diff и входы; artifacts совпали с Claude, manifest проверен после run.
- `kind/`: свежий kind-стенд, полный `-race` baseline, пять overlays,
  manifest, memory sampler, lifecycle logs и `result.json`.
- `a14-matrix.json`: 12 real запросов и 13 server records (8 real, 5 dry-run).
- `audit.py`, `acceptance-summary.json`: воспроизводимая проверка сохранённых
  traces, причин FAIL, source equality, cleanup, suspension и gates.
- `gate-results.json`, `anchors.txt`, `vet-b08.txt`, `gofmt.txt`,
  `diff-check.txt`: независимые targeted gates, все exit 0.

Результат: **62 PASS, 0 FAIL, 0 SKIP; 5/5 semantic kills; 782.1 s**.
Run без сна хоста; стенд удалён. Ключи/credentials не копировались в evidence.
Один Kubernetes v1.37.0/kind v0.33.0 профиль, MAP+webhook, не `system:` users.
Baseline под `-race`, overlays без `-race`. Это wire fixture, не Guard/PEP,
полный B08/B3 или runtime proof стабильности admission.

Повтор evidence audit из корня:

```sh
python3 -I -B handoff/REVIEW-codex-b08-admission6-2026-10-15-evidence/audit.py
```

Audit читает сохранённые логи и current sources, записывает два JSON-индекса;
стенд не создаёт. При последующей смене исходников сверка current hashes
закономерно откажет — для исторической перепроверки нужен рассмотренный snapshot.
