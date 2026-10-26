**Авторские результаты `011`, 26.10.2026**

Профиль — историческая цепочка `001–011` на owned disposable PostgreSQL 18.6,
образ `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Это не независимая приёмка, production migration или проверка подписи.

- `latest-run.json`: полный run4, exit 0; 4 ожидаемых RED на `010`, 7 GREEN,
  7 обнаруженных мутантов, 4 установочные проверки, 111 регрессий. Контейнер
  удалён, исходники не изменились и совпали с окончательным worktree.
- `current-gate.checks.json`: gate exit 0, 11/11, Go 1.26.10. Проверены
  текущие build/vet/gofmt/race, policy/history и vet пяти PG modules. Их live
  baselines не повторялись. Historical local-preservation claims остаются
  not_reproduced.
- `summary.json`: наблюдаемые commands/exit codes, версии Python/Go/actionlint,
  hashes migration/runner/workflow, числа и ограничения. Workflow проверен
  actionlint 1.7.12, exit 0; hosted run не наблюдался.
- `raw-runs.tar.gz`, `raw-files.json`: полные четыре SQL-прогона и source gate,
  включая snapshots, SQL/transcripts, mutation diffs, PostgreSQL logs и команды.
  Архив прочитан обратно, каждый файл сверён по SHA-256.
- `manifest.sha256`: hashes файлов этого пакета без самого manifest.

Run1 был промежуточным smoke на ранних bytes. Run2 и run3 завершились exit 1
из-за двух неверно адаптированных тестовых фикстур; они сохранены и не
засчитаны как дефекты/semantic kills. Окончательные результаты — только run4.

TEMP policy применяется операторским bootstrap отдельно к каждой клонированной
БД. Для shadow_vertical TEMP намеренно возвращён и созданы теневые каталоги
и таблицы. Этот усиленный тест не означает, что runtime оставлено право TEMP.
OID qualification относится к текущим ролям оператора; не доказывает их
историческое происхождение и не предотвращает откат БД на старый snapshot.
