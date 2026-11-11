# Evidence локального рабочего контура доставки v2

Проверенный запуск `53d06b785e123a16bd47e24dd8aa70c902487dbc`.
[Отчёт саморевью](../HANDOFF-codex-v2-delivery-work-2026-11-11.md).

- [Команды и exit codes](invocations.json) фиксируют итоговый запуск и
  проверки. [Первый stderr](startup/init-01.stderr) и
  [контроль прав](startup/permission.stderr) сохраняют исходный отказ.
- [Две доставки](runtime/verify.stdout) содержат подтверждения publisher,
  consumer и floor. [Журнал relay](runtime/relay.log) и
  [журнал consumer](runtime/consumer.log) показывают работу расписания.
- [Снимок работающих ресурсов](runtime/running.json),
  [docker ps](runtime/docker-ps.txt) и [подписи](runtime/signatures.json)
  сохраняют раздельные mounts, активные Docker ID и проверку OpenSSL.
- [Source gate](gate/checks.json), [Go race](gate/race.stdout.txt) и
  [сверка с Git](source-binding.json) фиксируют результаты саморевью.

Приватные файлы и PGDATA находятся в локальном рабочем каталоге.
Публичный ключ и подписанные снимки входят в этот пакет.
Сверка пакета выполняется командой `sha256sum -c MANIFEST.sha256`
из каталога evidence.
