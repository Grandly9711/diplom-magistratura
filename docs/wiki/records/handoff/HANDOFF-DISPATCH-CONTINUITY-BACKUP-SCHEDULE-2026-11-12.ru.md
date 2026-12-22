# Плановый бэкап рабочего реестра непрерывности

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.en.md) · [简体中文](HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.zh-CN.md)

</details>

<a id="плановый-бэкап-рабочего-реестра-непрерывности"></a>

Проверенная ревизия `34e6a6a4eefc5a62526b8e4bb9a4cac1bea6eade`. Настройку и саморевью выполнил один разработчик.

<a id="расписание-в-docker"></a>

## Расписание в Docker

В рабочем контуре запущен отдельный контейнер `aprime-delivery-work-dispatch-continuity-backup` с политикой `unless-stopped`. Он обрабатывает текущий слот при старте и запускает бэкап ежедневно в 03:00 МСК. После ошибки он повторяет попытку через 15 минут или в ближайший новый календарный слот. Работа использует общие блокировки dispatch и TLS-обслуживания. При занятой блокировке пробный запуск завершился с кодом 1 до создания архива.

Два первых запуска завершились на загрузке зависимостей. После добавления только для чтения монтирований SQL и файла проверки Pod контейнер создал архив. Сохранены оба диагностических сообщения.

[Инструкция запуска](../../../../scripts/docker-delivery/WORK-LOCAL.md#плановый-бэкап-рабочего-реестра) · [Диагностика первых запусков](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/startup-failures.jsonl) · [Проверка общей блокировки](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/maintenance-lock.stderr.txt)

<a id="архив-и-независимая-квитанция"></a>

## Архив и независимая квитанция

Автоматический запуск при старте обработал слот `2026-11-12`. Dispatch Authority сохранила квитанцию №4 с ID `32bef5d5-b7bb-4e61-bc5f-a9c1b5652252`. Повторное чтение из отдельной PostgreSQL подтвердило квитанцию, идентичность активного реестра, manifest и SHA-256 `sha256:4ea484000f425a6119543a9ebc036b090a3a46f5b58c15c36cead3cbb8bda9ba`. `pg_restore --list` показал данные `registry_identity`.

Архив находится на локальном диске в приватном каталоге `tmp/dispatch-continuity-backups/scheduled/2026-11-12/backup-4b0fa3a0734848a9aa6975831710d22c`. При повторном старте тот же контейнер зарегистрировал `already-archived` с той же квитанцией. Число квитанций осталось 4. Копия с изменёнными байтами получила отказ по SHA-256. Изолированная копия без квитанции привела к выбору нового пути для бэкапа. Следующий запуск назначен на 13 ноября 2026 в 03:00 МСК.

[Квитанция и сверка](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/working-verification.json) · [Журнал расписания](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/schedule.stdout.txt) · [Состав архива](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/pg-restore-list.txt)

<a id="сохранность-и-проверки"></a>

## Сохранность и проверки

Внешний floor сохранил последовательность 3. SHA-256 и inode consumer контрольная точка и ревизия источника 5 совпали. Совпали идентичности и времена запуска шести контейнеров доставки, топология dispatch и UID всех пяти доступных Deployment.

Четыре теста расписания прошли в Docker. В изолированной копии расчёт от времени завершения пропустил слот при переходе через 03:00. Календарный тест завершился с кодом 1. После восстановления штатного расчёта все четыре теста снова прошли. Штатный source gate в Docker прошёл 13 проверок. Сверены 735 входов с Git и отдельно смонтированный файл проверки Pod. Go race зарегистрировал 2440 PASS-событий тестов в 166 пакетах без FAIL.

[Исходное состояние](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/working-before.json) · [Тесты расписания](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/schedule-tests.stderr.txt) · [Контроль календарного теста](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/calendar-control.json) · [Сводка проверок](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/qualification.json) · [Контрольные суммы](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/SHA256SUMS)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.md)
