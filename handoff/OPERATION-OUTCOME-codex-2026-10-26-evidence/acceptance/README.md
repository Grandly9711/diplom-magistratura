**Авторская проверка AD-05 (`010`), 26.10.2026**

Этот пакет дополняет сохранённый checkpoint `283a811`. Файлы и manifest
родительского checkpoint не переписаны. Это авторские результаты; независимая
приёмка Claude остаётся открыта.

- `latest-run.json`: окончательный run4, exit 0 — 2 точных RED на `009`,
  26 GREEN, 7 мутантов поведения/прав, 3 установочных проверки и 3 их мутанта,
  85 регрессий. PostgreSQL 18.6, pinned image из отчёта; контейнер удалён.
- `current-gate.checks.json`: окончательный gate3, exit 0, 11/11. Go build,
  vet, gofmt, race; history policy/protocol; vet пяти PG modules. Live-прогоны
  этих пяти modules не запускались. Полные historical local-preservation
  claims остаются not_reproduced.
- `tooling.json`: actionlint 1.7.12 exit 0, Go 1.26.10 и SHA-256 workflow.
  Добавленный шаг CI проверен локально; GitHub-hosted run не выполнялся.
- `summary.json`: команды/exit codes, числа, ограничение приёмки и hashes
  окончательных migration, runner и workflow.
- `raw-runs.tar.gz` и `raw-files.json`: полные run3/run4 и gate1/gate2/gate3,
  с командами, sessions, SQLSTATE, mutation diffs, source snapshots и logs.
  Все bytes архива сверены обратно с перечнем SHA-256.
- `manifest.sha256`: хеши файлов этого нового пакета, кроме самого manifest.

Run3 завершился exit 1: тестовый мутант снял BEGIN, поэтому LOCK TABLE дал
`25P01` до позднего внедрённого fault. Это setup failure, не kill. Run4
проверяет вместо этого ранний COMMIT перед fault и замечает сохранённые DDL.
Gate1 завершился exit 1 из-за запрета sandbox на listening socket Go httptest.
Gate2 прошёл вне sandbox, но предшествует исправлению теста; окончательным
свидетельством текущих исходников служит gate3.

SQL signature fixtures остаются metadata. Проверки не доказывают настоящую
криптографию, production migration, PEP/TLS/Kubernetes, сетевой COMMIT loss
или crash PostgreSQL/хоста. FSM Attempt, AD-03/AD-04 и отдельная ветка
uncertainty этим срезом не меняются.
