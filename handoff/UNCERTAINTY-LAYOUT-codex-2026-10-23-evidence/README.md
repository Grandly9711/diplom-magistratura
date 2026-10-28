Авторский пакет переноса uncertainty, база `751f617`, 23.10.2026.
[Handoff](../HANDOFF-codex-uncertainty-layout-2026-10-23.md). Независимое ревью открыто.

- `before-api.txt`, `after-api.txt`: полный go doc, разница только в пути.
- `before-files.json`, `invariance.json`: service.go побайтно тот же;
  остальные Go edits равны замене import path с сортировкой gofmt.
- `comparison.json`: точные named outcomes до/после пяти PG modules,
  service controls, двух CAS mutants и root race (package path нормализован).
- `before/after-gate.checks.json`: исходные отчёты gate, оба 16/16.
- `before/after-controls.review.json`: исходные 9/9 controls, exit 0 при
  ожидаемых внутренних Go exit 1 и точных semantic diagnostics.
- `architecture-mutant.*`: application guard отвергает net/http в новом пути,
  даже при build tag ignore. Контроль не менял рабочие исходники.
- `raw-runs.tar.gz`: полные исходные до/после logs, source snapshots,
  SQL receipts, builds, commands и historical gate reports без нормализации.
  `raw-files.json` содержит SHA-256 каждого файла внутри архива.
- `clean-snapshot.*`: повтор live uncertaintyflowpg (22 PASS) и service
  controls (9/9) на git archive кандидата без untracked файлов, оба exit 0.
- `manifest.sha256`: хэши всех файлов этого пакета, кроме самого manifest.

Прежние закрытые packets не изменены. SKIP не засчитываются как PASS.
Исторические local-preservation claims остаются явно not_reproduced.
Первоначальные ad hoc probes ошибочно требовали неизменный порядок imports
после gofmt и равенство случайных контейнеров/tokens. Уточнённое сравнение
записано в invariance/comparison; эти отказы не являются RED продукта.
