# Evidence ротации TLS и продления Witness

Проверенный код `5717fa3c4468702b9342d003accd316cfffccb20`.
[Отчёт саморевью](../HANDOFF-codex-v2-delivery-tls-rotation-2026-11-11.md).

- [Команды и exit codes](invocations.json) фиксируют три попытки
  переключения, восстановление и итоговые проверки.
  [Первый stderr в gzip](attempts/rotate-01.stderr.gz),
  [результат восстановления](attempts/recover-01.stdout) и
  [второй отказ](attempts/rotate-02.stderr) сохранены вместе с исходниками
  тех попыток и журналами отката.
- [Итоговое переключение](runtime/rotate-03.stdout) и
  [проверка состояния](runtime/post-rotation.json) содержат сроки,
  результаты TLS, сохранённую ревизию и идентификаторы контейнеров.
  [OperationStore](runtime/operationstore-tls.txt),
  [floor](runtime/floor-tls.txt) и [feed](runtime/feed-tls.txt) содержат
  фрагменты журналов действующего контура.
- [Source gate](gate/checks.json), [Go race](gate/race.stdout.txt) и
  [сверка с Git](source-binding.json) относятся к финальной версии.
  [Черновой gate](attempts/gate-01.json) сохранил наблюдавшееся изменение
  исходников во время прогона.

Сверка выполняется командой `sha256sum -c MANIFEST.sha256` в каталоге
evidence. Приватные файлы остаются в локальном каталоге контура.
