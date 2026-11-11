# Evidence расписания доставки v2

Проверенный код `d4aa3ed59bb23f28cc7596fcd77e09fbe44f65fe`.
[Отчёт саморевью](../HANDOFF-codex-v2-delivery-schedule-2026-11-11.md).

- [Команды и exit codes](invocations.json) фиксируют проверенные запуски.
  [Живой отчёт](live-02/report.json), [relay](live-02/relay.log) и
  [consumer](live-02/consumer.log) содержат последовательность вызовов,
  подтверждения двух доставок и результат SIGTERM.
- [Первый отчёт](live-01/report.json) сохранил отказ парсинга вывода Compose
  с исходными журналами и [версией runner](live-01/check.py.snapshot).
  [Сверка исходников](source-binding.json) проверяет этот снимок и
  связывает итоговые прогоны с коммитом реализации.
- [Source gate](gate/checks.json) и [Go race](gate/race.stdout.txt)
  сохраняют результаты проверок. [Контроль интервала](interval-control/report.json)
  и [таймаут зависшего worker](watchdog/report.json) содержат сырые команды и
  журналы отдельных контейнеров без сети.
- [Очистка](cleanup-observation.json) фиксирует проверку ресурсов стенда.
  [Локальные образы](local-images.json) указывают сохранённые Docker ID.
  Для повторного запуска контрольных скриптов их исходный тег
  `schedule-smoke-20261111` можно восстановить из проверенного тега
  `d4aa3ed5`. Контроль интервала использует только образ relay.

Сверка пакета выполняется командой `sha256sum -c MANIFEST.sha256`
в этом каталоге.
