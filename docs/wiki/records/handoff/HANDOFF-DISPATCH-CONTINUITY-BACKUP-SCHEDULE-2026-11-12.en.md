# Planned backup of the working continuity registry

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.zh-CN.md)

</details>

<a id="плановый-бэкап-рабочего-реестра-непрерывности"></a>

Audited revision of `34e6a6a4eefc5a62526b8e4bb9a4cac1bea6eade`. Setting up and self-review was performed by one developer.

<a id="расписание-в-docker"></a>

## Schedule in Docker

A separate `aprime-delivery-work-dispatch-continuity-backup` container with a `unless-stopped` policy is launched in the working circuit. It handles the current slot at launch and runs the backup daily in 03:00 MSC. After an error, it repeats the attempt in 15 minutes or in the nearest new calendar slot. The work uses common dispatch locks and TLS service locks. With a busy lockdown, the trial run ended with the 1 code before the archive was created.

The first two launches ended up loading dependencies. After adding read-only mounts to SQL and a Pod check file, the container created an archive. Both diagnostic messages are saved.

[Launch instructions](../../../../scripts/docker-delivery/WORK-LOCAL.en.md#плановый-бэкап-рабочего-реестра) · [Diagnostics of the first launches](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/startup-failures.jsonl) · [Check of general lockdown](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/maintenance-lock.stderr.txt)

<a id="архив-и-независимая-квитанция"></a>

## Archive and Independent receipt

Automatic start at launch handled the `2026-11-12` slot. Dispatch Authority retained receipt No 4 with ID `32bef5d5-b7bb-4e61-bc5f-a9c1b5652252`. Re-reading from a separate PostgreSQL confirmed receipt, the active registry identity, manifest and SHA-256 `sha256:4ea484000f425a6119543a9ebc036b090a3a46f5b58c15c36cead3cbb8bda9ba`. `pg_restore --list` showed data from `registry_identity`.

The archive is located on a local disk in the `tmp/dispatch-continuity-backups/scheduled/2026-11-12/backup-4b0fa3a0734848a9aa6975831710d22c` private directory. On re-starting, the same container registered `already-archived` with the same receipt. The number receipt remains 4. A copy of the modified bytes was rejected by SHA-256. An isolated copy without receipt led to a new backup path. The next launch is scheduled for 13 November 2026 in 03:00 MSC.

[receipt and reconciliation](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/working-verification.json) · [Schedule journal](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/schedule.stdout.txt) · [Composition of the archive](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/pg-restore-list.txt)

<a id="сохранность-и-проверки"></a>

## Safety and verification

The outer floor retains the 3 sequence. SHA-256 and inode consumer checkpoint and 5 source revision matched. The identities and launch times of the six shipping containers, dispatch topology and UID of all five available Deployment coincided.

Four timetable tests were completed in Docker. In an isolated copy, the calculation of the completion time missed the slot when transitioning through 03:00. The calendar test ended with the code 1. After restoring the staff calculation, all four tests passed again. The staff source gate in Docker has passed 13 checks. 735 inputs with Git and a separately mounted Pod check file are verified. Go race recorded 2440 PASS test events in 166 packets without FAIL.

[Reference state](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/working-before.json) · [Schedule tests](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/schedule-tests.stderr.txt) · [Control of the calendar test](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/calendar-control.json) · [Summary of inspections](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/qualification.json) · [Checksums](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12-evidence/SHA256SUMS)

[Source document](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.md)
