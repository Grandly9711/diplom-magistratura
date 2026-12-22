# Transfer to reinstallation

<details>
<summary>In other languages</summary>

[Русский](MIGRATION.ru.md) · **English** · [简体中文](MIGRATION.zh-CN.md)

</details>

<a id="перенос-до-переустановки"></a>

The order for the future service window. Transferring, restoring, and running on a new host are `NOT RUN`. The test environment training status and data are stored separately.

<a id="инвентарь"></a>

## Inventory

| What to save | Composition and verification after copying |
| --- | --- |
| `/home/user/Documents/code/diplom-magistr` repository | Worktree, `.git`, refs, local commits, index, stash, reflog, uncomplicated and untraceable files. Separately take into account the necessary ignored files, external worktree, Git common dir, alternates, submodules and LFS if available. Take the Git bundle of an achievable story and compare it to a full copy. |
| Diploma and test | `/home/user/Documents/ChatGPT/reviw`, used attachments, archives for the manager, raw logs, manifests and SHA-256, revision tables. Find the test materials from `tmp`. Historical packets and links to check the original revisions. |
| Working delivery | `tmp/delivery-work`, launch configurations and subdirectories checkpoint/publication. Separate data of the original OperationStore and independent floor, their roles /OID and TLS-pins, publication history, job reports, relay/consumer queues, registered state Witness. Write the exact sequence, SHA-256 and bytes of checkpoint, floor, source revision, root, enrollment and current incarnation. |
| Working dispatch v3 | `tmp/dispatch-work`, operator records, Work and signed receipts, OperationStore, Policy Head, Dispatch Authority with Use magazine, independent anchor and registry. Save route anchors, diagrams, compatible images, separate archives, and external receipt. To kind save the state of etcd, UID, registration, valid RBAC and admission rules. |
| Performing images and dependencies | Record image IDs/digests, platform, versions of Docker/Compose, kind/Kubernetes, PostgreSQL, Go and migrations. If necessary, prepare a closed OCI - export accurate images and dependency cache for autonomous recovery. Check the registry capabilities and the presence of pinned artifacts. |
| Secrets and access | SSH/Git, Docker registry, Kubernetes operator, PostgreSQL TLS/LOGIN, KMS, signature keys, and root custody are all in a separate encrypted repository. Verify access restoration, fingerprint and the responsible owner. Record the secrets in a closed inventory. |

Untraceable files and index status are saved by a file copy. The Git bundle contains Git-portable objects and refs. The `git worktree list --porcelain` list and the absolute `--git-common-dir` show additional directories for the copy. In a separate list, check external paths from runbooks and env, such as tools in `/home/user/Documents/diplom-magistr-main/tmp/security-tools`, if they are needed for recovery. Write down versions and digests of the binary options used. Untracked data and local Git objects are considered confidential. [Git bundle](https://git-scm.com/docs/git-bundle)

<a id="граница-имеющегося-архива"></a>

## The boundary of the existing archive

The `tmp/dispatch-continuity-backups/` archive stores the `pg_dump -Fc` logic circuits `dispatch_continuity_core` and `dispatch_continuity_api` with manifest. receipt No 4 from the previous inspection is associated with the SHA-256 archive, checkpoint registry, active incarnation, source container, anchor head and digest journal. receipt is held by **Dispatch Authority**, outside the archive. Include a copy of the line in the inventory and save separately the current Authority and its history. [Backup and confirmation procedure](../../../../../sql/dispatchcontinuity/README.en.md#бэкап-и-восстановление-самого-реестра) · [receipt №4](../HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.en.md)

Separately reserve PostgreSQL globals and role binding, TLS and registration, Dispatch Authority, anchor, Policy Head, both OperationStore, independent floor and consumer checkpoint, Kubernetes and Witness. For each instance of PostgreSQL, fix the version and system identifier, OID database, schema, roles, tablespaces, WAL and recovery method. Select a consistent logical dump or physical backup with the required WAL. For a cold PGDATA file copy, first stop the corresponding PostgreSQL and turn on all instance volumes. For stateful containers, unloading the image retains the image. The data is stored in backup storage. [PostgreSQL reservation](https://www.postgresql.org/docs/18/backup.html) · [Working Docker - circuit](../../../../../scripts/docker-delivery/WORK-LOCAL.en.md)

<a id="окно-обслуживания-перед-стиранием-диска"></a>

## Service window before erasing the disk

1. Record Git `HEAD`, index status, working diff and untracked list. Select files and directories for encrypted media. Save the repository with Git common dir and the required review materials. Secrets and private states are divided into classes of access.
2. Close new Work and publications. Wait for authorized jobs to be completed and record unknown outcomes, active permissions, and independent Use. Suspend the scheduled registry backup to allow the operator to release the final receipt. Assign a window outside of TLS rotation. For a standard final archive, six inspected shipping containers must remain running, with the queue consistently drained and closed to new records. Remove stable floors and checkpoint and record how to block previous routes.
3. If qualified logical restoration of the v3 registry is used, remove the final archive and obtain the receipt after the external entries stop. Enclose the original Docker endpoint. While the operator is still reading the old database through the local Docker exec, write down the final `seal_source` mark to Dispatch Authority on the latest receipt. Turn off the source after the mark. Keep the independent Authority itself and its status in a protected copy. Losing the original to the mark requires a separate validation when closed Create.
4. After the final mark, stop writing services and make reservations for other domains. Keep the external checkpoint and the floor state separate from their rollback domains. Include the manifest numbers receipt, digests, time and scope set, stop order, status of unfinished works and source version.
5. On a separate encrypted copy with another media, check manifest and SHA-256. Disable, open again and unpack in a clean directory. Compare Git `HEAD`, refs, `git fsck --full`, index, working diff, untracked and availability of materials. Check checkpoint, parsing database archives and the ability to retrieve keys from a separate storage facility. From this copy, conduct a trial recovery in isolated databases with closed work routes in the steps below. Keep the check mark separate from the carrier. Finish the check before erasing.

An example of Git recording is a slice for a future window. `backup_dir` points to a new private directory on an already mounted encrypted medium. The file copy command is selected after an inventory of ignored files, secrets, worktree, and PostgreSQL data.

~~~sh
umask 077
repo='/home/user/Documents/code/diplom-magistr'
git -C "$repo" rev-parse HEAD > "$backup_dir/HEAD.txt"
git -C "$repo" worktree list --porcelain > "$backup_dir/worktrees.txt"
git -C "$repo" status --porcelain=v1 -uall -z > "$backup_dir/git-status.z"
git -C "$repo" diff --binary > "$backup_dir/worktree.diff"
git -C "$repo" diff --cached --binary > "$backup_dir/index.diff"
git -C "$repo" bundle create "$backup_dir/diplom-magistr.bundle" --all HEAD
git -C "$repo" bundle verify "$backup_dir/diplom-magistr.bundle"
~~~

<a id="восстановление-рабочего-контура"></a>

## Restoration of the working circuit

Deploy a trial copy on an isolated new host with closed dispatch, stopped relay/consumer/maintenance and disabled auto-start of work services. Restore PostgreSQL in each selected method. Verify compliance schemes, version, roles/OID, identities, TLS pins, logs and old Use entries. Docker IDs and addresses after reinstallation check by the actual contour and make the necessary operator registration. Copies of operator files serve as the basis for reconciliation.

- Floor recovers by external accurate heads, individual recovery powers and confirmed incarnation. Compare local bytes and SHA-256 checkpoint with independent floor. With the same sequence and different bytes, leave the consumer closed. In case of confirmed advance, the authority applies the stipulated roll-forward. On the new volume, write a new inode. Check the audits and signatures of the original publication. [Floor restoration](../ADR-2026-11-08-FLOOR-REINCARNATION.en.md)
- The registry is activated by final receipt, source fencing, live anchor and Dispatch Authority. Until confirmed, the new Create must refuse. Fresh scoped LOGIN and TLS pins are attached to the current physical base. In case of joint loss or rollback of independent journals and floor, leave working entries closed. A new replica of an old tree does not, by itself, restore lost late facts. [Qualifications for working recovery v3](../HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.en.md)
- Compare existing Deployments with UID, API registration and RBAC. The Independent Observe confirms the previous condition. After qualifying, open the permitted scope for a separate fresh Work. Old and uncertain transactions are subject to regular reconciliation. Update schedules and verify the safety of floor and checkpoint.

For VM training, the selected Git revision and synthetic kits are exported. Encrypted copies, working PKI and accesses are used only when restoring the operating circuit.

[Source document](../../../../../handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.md)
