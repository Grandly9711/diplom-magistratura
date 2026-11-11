# Evidence автоматического продления TLS и Witness

Проверенный код `c7ff0ac362c517dbb409ef09473037b3dd5ed292`.
[Отчёт саморевью](../HANDOFF-codex-v2-delivery-tls-renewal-2026-11-11.md).

- [Команды и exit codes](invocations.json) фиксируют прочитанные сроки,
  фактическое продление, запуск cron и проверку исходников.
- [Исходное состояние](runtime/baseline.json),
  [штатная проверка](runtime/current-check.json) и
  [продление](runtime/renewed.stdout) содержат сроки и подтверждение
  сохранённого floor.
- [Квитанция cron](runtime/cron-receipt.json),
  [установленный блок](runtime/installed-cron.txt) и
  [работающие контейнеры](runtime/docker-ps.txt) фиксируют реальный
  запуск планировщиком. Остальные записи представлены только дайджестом.
- [Source gate](gate/checks.json), [Go race](gate/race.stdout.txt) и
  [сверка с Git](source-binding.json) относятся к версии реализации.

Сверка пакета выполняется командой `sha256sum -c MANIFEST.sha256`
в каталоге evidence.
