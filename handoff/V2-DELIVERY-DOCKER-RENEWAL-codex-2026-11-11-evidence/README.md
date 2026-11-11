# Evidence переноса расписания обслуживания в Docker

Проверенный код `6142f0bf75c9dd75f7e4ab2fb29f9d8c8a4994fa`.
[Отчёт переноса](../HANDOFF-codex-v2-delivery-docker-renewal-2026-11-11.md).

- [Команды и exit codes](invocations.json) фиксируют удаление блока cron,
  запуск контейнера, перезапуск и стандартный source gate.
- [Удаление cron](runtime/cron-removal.stdout),
  [первый запуск](runtime/docker-receipt.json),
  [перезапуск и подготовка TLS](runtime/restart-receipt.json) фиксируют
  действия с существующим контуром и результаты проверки состояния.
- [Журнал](runtime/maintenance.stdout) и
  [список контейнеров](runtime/docker-ps.txt) сохраняют действующее
  расписание. [Сверка с Git](source-binding.json) и
  [source gate](gate/checks.json) связывают проверки с кодом.

Сверка пакета выполняется командой `sha256sum -c MANIFEST.sha256`
в каталоге evidence.
