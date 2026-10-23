Авторский пакет Codex для `007`, 23.10.2026, база `5f8034a`.
[Handoff и границы](../HANDOFF-codex-plan-admission-2026-10-23.md).
Независимая приёмка реализации ожидается.

- `pb-baseline/`: повтор probe Claude на `001–006`. Семь недопустимых
  трасс и легальный контроль дошли до executing; остальные два контроля
  отказали ожидаемо. Exit 0 означает успешное измерение дефекта.
- `verified-main/`: окончательные SQL/runner/codec snapshots, 52 GREEN,
  20 убитых мутантов, SQL transcripts и commands; exit 0.
- `verified-extra/`: окончательные 10 GREEN и 3 отказа установки; exit 0.
- `historical-regression/`: исходный runner `006`, 77 регрессий и его
  RED/GREEN/mutants; это прежний профиль до `007`, exit 0.
- `current-gate/`: 16/16 текущих Go/PG проверок и pinned historical protocol
  profile; exit 0. `full_original_audits_reproduced=false` сохранён.
- `candidate-sources/`: supplemental runner/workflow с инертным `.snapshot`.
- `actionlint.*`: результат локальной проверки workflow. GitHub run NOT RUN.
- `clean-snapshot.json`, `clean-snapshot-runs.tar.gz`: повтор обоих новых
  runner на git archive кандидата, без untracked files; внутри raw receipts
  52/20 и 10/3, хэши каждого файла перечислены в JSON.
- `development-runs.tar.gz`: промежуточные прогоны, включая ошибки setup в
  smoke1/smoke2 и непригодный oracle в full2. Эти ошибки не засчитаны как RED
  или killed mutants. Архив сохраняет точные исходные bytes/пути;
  `development-files.json` перечисляет SHA-256 каждого файла в архиве.
- `manifest.sha256`: SHA-256 всех файлов этого пакета, кроме самого manifest.

Все окончательные snapshots сверены с исходниками кандидата перед коммитом.
SQL-фикстуры не доказывают Kubernetes I/O, TLS или криптографию. Часть raw logs
содержит пробелы исходных psql transcripts; они не нормализованы.
