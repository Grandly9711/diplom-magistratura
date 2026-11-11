# Evidence автоматической доставки v2

Проверенный код `2253851f044317b2e9e6a0ac6cf686d5af99829e`.
[Отчёт саморевью](../HANDOFF-codex-v2-delivery-dispatch-2026-11-11.md).

- [Команды и exit codes](invocations.json) содержат исходные аргументы
  финальных проверок. Все образы брались из локального Docker-кэша.
- [Живой результат](live/report.json), [stdout](live/runner.stdout) и
  [kind-отчёт](live/kind-report.json) содержат ожидаемые отрицательные
  сценарии, подтверждённые backend COMMIT, результаты consumer и очистку.
- [Source gate](gate/checks.json) и [сырые Go race-события](gate/race.stdout.txt)
  фиксируют свежую проверку источников и вызов закреплённого исторического
  протокола. Объём испытаний отмечен в самих отчётах.
- [Сверка исходников](source-binding.json), [контроль очистки](cleanup-observation.json)
  и [проверка подписей](saved-signatures.json) связывают результаты с Git и
  публичными подписанными снимками. Для повторной проверки OpenSSL примонтируйте
  сохранённый каталог `live` в `/live` и
  [скрипт](check-saved-signatures.py) в `/verify.py`, как в записанной команде.

Для сверки неизменности пакета запустите `sha256sum -c MANIFEST.sha256`
в этом каталоге. В пакет включены публичные ключи, снимки и журналы.
