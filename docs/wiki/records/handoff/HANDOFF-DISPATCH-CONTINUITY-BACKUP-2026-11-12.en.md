# Backup and Restore the Continuity Registry

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.zh-CN.md)

</details>

<a id="бэкап-и-восстановление-реестра-непрерывности"></a>

Audited revision of `2f8c31544010c5ed0f90edfccf7141b5a741b487`. Implementation, deployment and self-review are performed by one developer.

<a id="рабочий-архив"></a>

## Working archive

Under `dispatch_lock`, the 002 Registry Migration and Dispatch Authority 005 Migration are installed. The operator team filmed `pg_dump -Fc` in the same exported read-only snapshot in which they calculated digest registry status. The full log coincided with an independent anchor. Dispatch Authority has accepted receipt sequences of 1 with accurate SHA-256 archive and registry status.

The first working archive is in `tmp/dispatch-continuity-backups/2026-11-12-initial`. The directory has a `0700` mode and `0600` files. For the next copy, the operator runs the same command with a new directory. The exact bytes of the working archive are restored to a one-time PostgreSQL with the Docker network `none`. Logical digest matched. The new physical identity was rejected by `require_active` with the code psql 3. The check container is removed.

[Recovery command and order](../../../../sql/dispatchcontinuity/README.en.md) · [Working receipt](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-2026-11-12-evidence/working-backup-receipt.json) · [Verification of the working archive](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-2026-11-12-evidence/working-archive-restore.json)

<a id="сквозной-docker-стенд"></a>

## Through Docker - test environment

On the separate test environment worked proxy v3, Kubernetes kind with Cilium and independent PostgreSQL 18.6. An exact restored copy with a worker within test environment LOGIN/OID refused the approved Create. Local consumption survived, the new Use and POST were zero, Observe returned HTTP 404.

The old archive, the mismatched digest candidate and the available old endpoint gave separate rejections. A late entry, absent from the last archive, rejected confirmation even under former magazine heads. A new archive has been removed from the fenced original. The final mark is saved in Dispatch Authority until the original stops. While the registry remained unconfirmed, the exact new copy again refused to create.

After the original was stopped, the operator confirmed full status on independent receipt. The old LOGIN was left without clearance, a new approved assignment through the fresh scoped LOGIN received the HTTP 201. The independent Observe confirmed UID, while the magazine retained the original Use and added one new one. All nine inspections and test environment cleanup were completed. The confirmed path uses the logical archive in the new database and the final mark of the fenced source.

[Report test environment](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-2026-11-12-evidence/docker-report.json) · [Log run.](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-2026-11-12-evidence/docker.stdout.txt)

<a id="сохранность-и-исходники"></a>

## Safety and source materials

In the operating circuit, the original LOGIN after migration received the previous tolerance for TLS 1.3. The same UID, container start times, floor sequence 3, SHA-256 and inode consumer checkpoint and 5 source revisions are verified.

The Docker source gate has passed 13 inspections. 732 input is verified with Git. Go race recorded 2440 PASS events in 166 packets without FAIL.

[Reconciliation of the working circuit](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-2026-11-12-evidence/working-preservation.json) · [Summary of the original gate](../../../../handoff/DISPATCH-CONTINUITY-BACKUP-2026-11-12-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.md)
