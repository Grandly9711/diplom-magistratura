# Restoration of the Continuity Work Registry in Docker

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.zh-CN.md)

</details>

<a id="восстановление-рабочего-реестра-непрерывности-в-docker"></a>

Audited revision of `25b32752beda3b45685ffbd9fca842260fc57eb2`. Recovery and self-review was performed by one developer.

<a id="архив-и-подтверждение"></a>

## Archive and confirmation

Two separate approved Work s with precise scope and different goals are used to verify failure and successfully Create. The final logical archive of the working register included their bindings. Its SHA-256 and full registry status coincided with the independent receipt Dispatch Authority No. 2. The archive is restored to the new PostgreSQL with separate PGDATA and fresh scoped TLS clients. Prior to confirmation, the physical identity of the old base was fixed in the restored copy.

The source container is offline. Before it stops, the final mark of the fence is recorded with Dispatch Authority. After stopping, the confirmation checked that mark, archive, candidate and live anchor and log. The original container is left stopped with the autostart switched off. His PGDATA `continuity-data` is saved.

[Recovery report](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-restore.json) · [Transition log](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/cutover.stdout.txt) · [Confirmation procedure](../../../../sql/dispatchcontinuity/README.en.md#бэкап-и-восстановление-самого-реестра)

<a id="create-до-и-после-подтверждения"></a>

## Create before and after confirmation

Prior to confirmation, the same proxy image v3 was rejected by PostgreSQL `registry database instance requires independent confirmation`. The task ended with the code 1, local consume is preserved. In an independent journal and audit Kubernetes appeared 0 new Use and 0 new Create. A separate Observe has returned HTTP 404.

After confirmation, the fresh Work via proxy v3 received HTTP 201 for `test-ns/test-app-continuity-recovered`. The independent Observe returned HTTP 200 with UID `3029592c-99dc-4f66-8d0c-4ee46665c0ec`. The magazine retained four previous Uses and added one new. Repeat the task ended with 1 code without a new Use or Create.

[Refusal to confirm](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/before-confirmation.json) · [Successful mission](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/positive-job.json) · [Session Log PostgreSQL](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/registry-session.log)

<a id="состояние-после-перехода"></a>

## Post-transition status

The standard proxy v3 uses a restored registry with the former core scope `coordination-continuity`. The original signed Work files and the historical receipt Create files are saved. Both test scopes have been stopped. The additional LOGIN is translated into NOLOGIN. The Create condition and the former Observe rights have been returned. For the new Deployment, access to UPDATE is retained. `test-ns` quota increased from 4 to 5 pod. All five Deployment s have one available replica, while the four previous UID s are the same.

The outer floor retains the 3 sequence. SHA-256 and inode consumer checkpoint, 5 source revision and identity and start times of the six shipping containers coincided with the original snapshot. The standard team took the backup of the active registry from the independent receipt No. 3. The working archives with receipt No 2 and No 3 are in the private catalogues `tmp/dispatch-continuity-backups/2026-11-12-cutover-467bfcdf` and `tmp/dispatch-continuity-backups/2026-11-12-restored-467bfcdf`.

The staff source gate in Docker has passed 13 checks. 732 input is verified with Git. Go race recorded 2440 PASS test events in 166 packets without FAIL.

[Reference snapshot](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-before.json) · [Final reconciliation and receipt No 3](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-verification.json) · [Source verification](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/source-gate.json) · [Log Go race](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/go-race.jsonl.gz) · [Summary of inspections](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/qualification.json) · [Checksums](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/SHA256SUMS)

[Source document](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md)
